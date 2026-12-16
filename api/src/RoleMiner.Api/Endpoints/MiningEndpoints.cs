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

}
