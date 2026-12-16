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

}
