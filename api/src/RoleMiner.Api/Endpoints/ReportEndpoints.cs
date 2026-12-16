using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.EntityFrameworkCore;
using RoleMiner.Api.Data;
using RoleMiner.Api.Domain;
using RoleMiner.Api.Dtos;

namespace RoleMiner.Api.Endpoints;

public static class ReportEndpoints
{
    public static IEndpointRouteBuilder MapReportEndpoints(this IEndpointRouteBuilder app)
    {
        app.MapGet("/api/reports/summary", Summary).WithTags("Reports")
            .WithSummary("KPIs for a dashboard: users, grants, violations by severity, last run's coverage");
        return app;
    }

    private static async Task<Ok<SummaryDto>> Summary(AppDbContext db, CancellationToken ct)
    {
        var bySeverity = await db.SodViolations.GroupBy(v => v.Severity)
            .Select(g => new { Severity = g.Key, Count = g.Count() })
            .ToDictionaryAsync(x => x.Severity, x => x.Count, ct);
        var violations = Severity.All.ToDictionary(s => s, s => bySeverity.GetValueOrDefault(s));

        var lastRun = await db.MiningRuns.AsNoTracking()
            .OrderByDescending(r => r.StartedAt).ThenByDescending(r => r.Id)
            .Select(r => new LastRunDto(r.Id, r.StartedAt, r.Algorithm, r.RoleCount, r.Coverage, r.Silhouette,
                r.DirectGrants, r.Ari))
            .FirstOrDefaultAsync(ct);

        return TypedResults.Ok(new SummaryDto(
            Users: await db.Users.CountAsync(ct),
            Permissions: await db.Permissions.CountAsync(ct),
            Grants: await db.UserPermissions.CountAsync(ct),
            SodRules: await db.SodRules.CountAsync(ct),
            Violations: violations.Values.Sum(),
            UsersInViolation: await db.SodViolations.Select(v => v.UserId).Distinct().CountAsync(ct),
            ViolationsBySeverity: violations,
            LastRun: lastRun));
    }
}
