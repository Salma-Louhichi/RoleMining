using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.EntityFrameworkCore;
using RoleMiner.Api.Data;
using RoleMiner.Api.Domain;
using RoleMiner.Api.Dtos;
using RoleMiner.Api.Services;

namespace RoleMiner.Api.Endpoints;

/// <summary>Segregation of Duties: rules, detective check (violations) and preventive check (access requests).</summary>
public static class SodEndpoints
{
    public static IEndpointRouteBuilder MapSodEndpoints(this IEndpointRouteBuilder app)
    {
        var g = app.MapGroup("/api/sod").WithTags("Segregation of Duties");
        g.MapGet("/rules", ListRules).WithSummary("List SoD rules");
        g.MapGet("/rules/{id:int}", GetRule).WithName("GetSodRule").WithSummary("Get one SoD rule");
        g.MapPost("/rules", CreateRule)
            .WithSummary("Add a rule")
            .WithDescription("Two different, existing permissions; severity low|medium|high; a pair can only be " +
                             "covered by one rule (in either order). Example: " +
                             "{\"name\":\"Create vendor vs approve payment\",\"permissionAId\":5,\"permissionBId\":10," +
                             "\"severity\":\"high\"}");
        g.MapDelete("/rules/{id:int}", DeleteRule).WithSummary("Remove a rule");
        g.MapGet("/violations", ListViolations)
            .WithSummary("Detective check: users who currently hold both sides of a rule")
            .WithDescription("Optional severity filter: low | medium | high.");

        app.MapPost("/api/access-requests/check", CheckAccessRequest).WithTags("Access requests")
            .WithSummary("Preventive check: would granting this permission to this user create an SoD violation?")
            .WithDescription("Example body: {\"userId\": 12, \"permissionId\": 10}. allowed=false means the request " +
                             "should be blocked or sent for an exception approval; conflicts lists the rules.");
        return app;
    }

    // filter and sort on the entity first: EF cannot translate member access after a constructor projection
    private static IQueryable<SodRuleDto> RuleDtos(IQueryable<SodRule> rules) =>
        rules.AsNoTracking().Select(r => new SodRuleDto(r.Id, r.Name, r.PermissionAId, r.PermissionA.Code,
            r.PermissionBId, r.PermissionB.Code, r.Severity));

    private static async Task<Ok<List<SodRuleDto>>> ListRules(AppDbContext db, CancellationToken ct) =>
        TypedResults.Ok(await RuleDtos(db.SodRules.OrderBy(r => r.Id)).ToListAsync(ct));

    private static async Task<Results<Ok<SodRuleDto>, ProblemHttpResult>> GetRule(int id, AppDbContext db,
        CancellationToken ct) =>
        await RuleDtos(db.SodRules.Where(r => r.Id == id)).FirstOrDefaultAsync(ct) is { } rule
            ? TypedResults.Ok(rule)
            : Problems.NotFound("SoD rule", id);

    private static async Task<Results<CreatedAtRoute<SodRuleDto>, ValidationProblem>> CreateRule(
        CreateSodRuleRequest request, AppDbContext db, ISodService sod, CancellationToken ct)
    {
        var ids = new[] { request.PermissionAId, request.PermissionBId };
        var known = (await db.Permissions.Where(p => ids.Contains(p.Id)).Select(p => p.Id).ToListAsync(ct)).ToHashSet();
        var rules = await SodQueries.LoadRulesAsync(db, ct);
        var errors = sod.ValidateNewRule(request, known, rules);
        if (errors.Count > 0) return TypedResults.ValidationProblem(errors);

        var rule = new SodRule
        {
            Name = request.Name.Trim(),
            PermissionAId = request.PermissionAId,
            PermissionBId = request.PermissionBId,
            Severity = request.Severity,
        };
        db.SodRules.Add(rule);
        await db.SaveChangesAsync(ct);
        var dto = await RuleDtos(db.SodRules.Where(r => r.Id == rule.Id)).FirstAsync(ct);
        return TypedResults.CreatedAtRoute(dto, "GetSodRule", new { id = rule.Id });
    }

    private static async Task<Results<NoContent, ProblemHttpResult>> DeleteRule(int id, AppDbContext db,
        CancellationToken ct)
    {
        var deleted = await db.SodRules.Where(r => r.Id == id).ExecuteDeleteAsync(ct);
        return deleted == 0 ? Problems.NotFound("SoD rule", id) : TypedResults.NoContent();
    }

    private static async Task<Results<Ok<List<SodViolationDto>>, ValidationProblem>> ListViolations(
        string? severity, AppDbContext db, CancellationToken ct)
    {
        if (severity is not null && !Severity.IsValid(severity))
            return TypedResults.ValidationProblem(new Dictionary<string, string[]>
            {
                ["severity"] = [$"severity must be one of: {string.Join(", ", Severity.All)}."],
            });

        var query = from v in db.SodViolations
                    join u in db.Users on v.UserId equals u.Id
                    select new { v, u.Username };
        if (severity is not null) query = query.Where(x => x.v.Severity == severity);
        var rows = await query
            .OrderBy(x => x.v.Severity == Severity.High ? 0 : x.v.Severity == Severity.Medium ? 1 : 2)
            .ThenBy(x => x.v.RuleId).ThenBy(x => x.Username)
            .Select(x => new SodViolationDto(x.v.RuleId, x.v.RuleName, x.v.Severity, x.v.UserId, x.Username))
            .ToListAsync(ct);
        return TypedResults.Ok(rows);
    }

    private static async Task<Results<Ok<AccessCheckResponse>, ProblemHttpResult>> CheckAccessRequest(
        AccessCheckRequest request, AppDbContext db, ISodService sod, CancellationToken ct)
    {
        if (!await db.Users.AnyAsync(u => u.Id == request.UserId, ct)) return Problems.NotFound("User", request.UserId);
        var permission = await db.Permissions.AsNoTracking().FirstOrDefaultAsync(p => p.Id == request.PermissionId, ct);
        if (permission is null) return Problems.NotFound("Permission", request.PermissionId);

        var held = (await db.UserPermissions.Where(up => up.UserId == request.UserId)
            .Select(up => up.PermissionId).ToListAsync(ct)).ToHashSet();
        var rules = await SodQueries.LoadRulesAsync(db, ct);
        var outcome = sod.CheckAccessRequest(held, request.PermissionId, rules);

        var otherIds = outcome.Conflicts.Select(c => c.ConflictingPermissionId).ToList();
        var codes = await db.Permissions.Where(p => otherIds.Contains(p.Id)).ToDictionaryAsync(p => p.Id, p => p.Code, ct);
        var conflicts = outcome.Conflicts.Select(c => new ConflictDto(c.Rule.Id, c.Rule.Name, c.Rule.Severity,
            c.ConflictingPermissionId, codes[c.ConflictingPermissionId])).ToList();
        return TypedResults.Ok(new AccessCheckResponse(request.UserId, request.PermissionId, permission.Code,
            outcome.AlreadyHeld, outcome.Allowed, conflicts));
    }
}
