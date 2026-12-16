using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.EntityFrameworkCore;
using RoleMiner.Api.Data;
using RoleMiner.Api.Dtos;
using RoleMiner.Api.Services;

namespace RoleMiner.Api.Endpoints;

/// <summary>Mining runs (written by the Python miner) and the candidate roles they propose.</summary>
public static class MiningEndpoints
{
    public static IEndpointRouteBuilder MapMiningEndpoints(this IEndpointRouteBuilder app)
    {
        var g = app.MapGroup("/api/mining-runs").WithTags("Role mining");
        g.MapGet("/", ListRuns).WithSummary("Run history with KPIs (role count, coverage, silhouette, ARI)");
        g.MapGet("/{id:int}/roles", GetRoles)
            .WithSummary("Proposed roles of a run, with permissions, support, members and toxic-role check")
            .WithDescription("toxicRules lists the SoD rules a proposed role would break if it became official. " +
                             "A role with toxic rules must not be approved as is.");
        return app;
    }

    private static async Task<Ok<List<MiningRunDto>>> ListRuns(AppDbContext db, CancellationToken ct)
    {
        var runs = await db.MiningRuns.AsNoTracking()
            .OrderByDescending(r => r.StartedAt).ThenByDescending(r => r.Id)
            .Select(r => new MiningRunDto(r.Id, r.StartedAt, r.Algorithm, r.ParamsJson, r.RoleCount, r.Silhouette,
                r.Coverage, r.DirectGrants, r.Ari))
            .ToListAsync(ct);
        return TypedResults.Ok(runs);
    }

    private static async Task<Results<Ok<List<CandidateRoleDto>>, ProblemHttpResult>> GetRoles(
        int id, AppDbContext db, ISodService sod, CancellationToken ct)
    {
        if (!await db.MiningRuns.AnyAsync(r => r.Id == id, ct)) return Problems.NotFound("Mining run", id);

        var roles = await db.CandidateRoles.AsNoTracking().Where(r => r.RunId == id)
            .OrderByDescending(r => r.MemberCount).ThenBy(r => r.Id)
            .Select(r => new
            {
                r.Id, r.Name, r.MemberCount,
                Permissions = r.Permissions.OrderByDescending(p => p.Support).ThenBy(p => p.Permission.Code)
                    .Select(p => new RolePermissionDto(p.PermissionId, p.Permission.Code, p.Support)).ToList(),
                Members = r.Members.OrderBy(m => m.User.Username)
                    .Select(m => new RoleMemberDto(m.UserId, m.User.Username)).ToList(),
            })
            .AsSplitQuery()
            .ToListAsync(ct);
        var rules = await SodQueries.LoadRulesAsync(db, ct);

        var result = roles.Select(r => new CandidateRoleDto(r.Id, r.Name, r.MemberCount, r.Permissions, r.Members,
            sod.FindViolatedRules(r.Permissions.Select(p => p.PermissionId).ToHashSet(), rules)
                .Select(x => new RuleRefDto(x.Id, x.Name, x.Severity)).ToList())).ToList();
        return TypedResults.Ok(result);
    }
}
