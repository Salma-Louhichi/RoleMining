using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.EntityFrameworkCore;
using RoleMiner.Api.Data;
using RoleMiner.Api.Dtos;

namespace RoleMiner.Api.Endpoints;

/// <summary>Users and the permission catalogue.</summary>
public static class DirectoryEndpoints
{
    public static IEndpointRouteBuilder MapDirectoryEndpoints(this IEndpointRouteBuilder app)
    {
        var users = app.MapGroup("/api/users").WithTags("Users");
        users.MapGet("/", ListUsers)
            .WithSummary("List users (paginated)")
            .WithDescription("Optional filter on department. page is 1-based; pageSize 1..200 (default 50).");
        users.MapGet("/{id:int}/permissions", GetUserPermissions)
            .WithSummary("A user's grants, each marked as coming from their mined role or as a direct grant")
            .WithDescription("Uses the latest mining run unless runId is given. Direct grants are what an access " +
                             "review should look at.");

        app.MapGet("/api/permissions", ListPermissions).WithTags("Permissions")
            .WithSummary("Permission catalogue with risk level and number of holders");
        return app;
    }

    private static async Task<Results<Ok<PagedResult<UserDto>>, ValidationProblem>> ListUsers(
        AppDbContext db, string? department, CancellationToken ct, int page = 1, int pageSize = Paging.DefaultPageSize)
    {
        if (Paging.Validate(page, pageSize) is { } errors) return TypedResults.ValidationProblem(errors);

        var query = db.Users.AsNoTracking();
        if (!string.IsNullOrWhiteSpace(department)) query = query.Where(u => u.Department == department);
        var total = await query.CountAsync(ct);
        var items = await query.OrderBy(u => u.Id)
            .Skip((page - 1) * pageSize).Take(pageSize)
            .Select(u => new UserDto(u.Id, u.Username, u.Department, u.JobTitle, u.Source, u.Permissions.Count))
            .ToListAsync(ct);
        return TypedResults.Ok(new PagedResult<UserDto>(items, page, pageSize, total));
    }

    private static async Task<Results<Ok<UserPermissionsDto>, ProblemHttpResult>> GetUserPermissions(
        int id, int? runId, AppDbContext db, CancellationToken ct)
    {
        var user = await db.Users.AsNoTracking().Where(u => u.Id == id)
            .Select(u => new { u.Id, u.Username }).FirstOrDefaultAsync(ct);
        if (user is null) return Problems.NotFound("User", id);

        var run = runId ?? await db.MiningRuns.OrderByDescending(r => r.StartedAt).ThenByDescending(r => r.Id)
            .Select(r => (int?)r.Id).FirstOrDefaultAsync(ct);
        if (runId is not null && !await db.MiningRuns.AnyAsync(r => r.Id == runId, ct))
            return Problems.NotFound("Mining run", runId.Value);

        var role = run is null
            ? null
            : await db.CandidateRoles.AsNoTracking()
                .Where(r => r.RunId == run && r.Members.Any(m => m.UserId == id))
                .Select(r => new { r.Name, PermissionIds = r.Permissions.Select(p => p.PermissionId).ToList() })
                .FirstOrDefaultAsync(ct);
        var rolePerms = role?.PermissionIds.ToHashSet() ?? [];

        var grants = await db.UserPermissions.AsNoTracking().Where(up => up.UserId == id)
            .OrderBy(up => up.Permission.Code)
            .Select(up => new { up.PermissionId, up.Permission.Code, up.Permission.Application,
                up.Permission.RiskLevel, up.GrantedAt })
            .ToListAsync(ct);

        var items = grants.Select(g => rolePerms.Contains(g.PermissionId)
                ? new UserPermissionDto(g.PermissionId, g.Code, g.Application, g.RiskLevel, "role", role!.Name, g.GrantedAt)
                : new UserPermissionDto(g.PermissionId, g.Code, g.Application, g.RiskLevel, "direct", null, g.GrantedAt))
            .ToList();
        return TypedResults.Ok(new UserPermissionsDto(user.Id, user.Username, run, items));
    }

    private static async Task<Ok<List<PermissionDto>>> ListPermissions(AppDbContext db, CancellationToken ct)
    {
        var items = await db.Permissions.AsNoTracking().OrderBy(p => p.Code)
            .Select(p => new PermissionDto(p.Id, p.Code, p.Application, p.RiskLevel,
                db.UserPermissions.Count(up => up.PermissionId == p.Id)))
            .ToListAsync(ct);
        return TypedResults.Ok(items);
    }
}
