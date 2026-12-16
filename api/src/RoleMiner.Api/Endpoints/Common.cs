using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.EntityFrameworkCore;
using RoleMiner.Api.Data;
using RoleMiner.Api.Services;

namespace RoleMiner.Api.Endpoints;

internal static class Paging
{
    public const int DefaultPageSize = 50;
    public const int MaxPageSize = 200;

    /// <summary>Returns validation errors for bad paging values, or null when they are fine.</summary>
    public static Dictionary<string, string[]>? Validate(int page, int pageSize)
    {
        var errors = new Dictionary<string, string[]>();
        if (page < 1) errors["page"] = ["page must be >= 1."];
        if (pageSize is < 1 or > MaxPageSize) errors["pageSize"] = [$"pageSize must be between 1 and {MaxPageSize}."];
        return errors.Count == 0 ? null : errors;
    }
}

internal static class Problems
{
    public static ProblemHttpResult NotFound(string what, int id) =>
        TypedResults.Problem(title: $"{what} not found", detail: $"No {what.ToLowerInvariant()} with id {id}.",
            statusCode: StatusCodes.Status404NotFound);
}

internal static class SodQueries
{
    public static Task<List<SodRuleInfo>> LoadRulesAsync(AppDbContext db, CancellationToken ct) =>
        db.SodRules.AsNoTracking()
            .Select(r => new SodRuleInfo(r.Id, r.Name, r.PermissionAId, r.PermissionBId, r.Severity))
            .ToListAsync(ct);
}
