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

}
