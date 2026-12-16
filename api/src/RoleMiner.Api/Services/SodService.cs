using RoleMiner.Api.Domain;
using RoleMiner.Api.Dtos;

namespace RoleMiner.Api.Services;

public sealed class SodService : ISodService
{
    public AccessCheckOutcome CheckAccessRequest(IReadOnlyCollection<int> heldPermissionIds, int requestedPermissionId,
        IEnumerable<SodRuleInfo> rules)
    {
        var held = heldPermissionIds as ISet<int> ?? heldPermissionIds.ToHashSet();
        var conflicts = rules
            .Where(r => r.Involves(requestedPermissionId) && held.Contains(r.Other(requestedPermissionId)))
            .Select(r => new SodConflict(r, r.Other(requestedPermissionId)))
            .OrderBy(c => SeverityRank(c.Rule.Severity))
            .ThenBy(c => c.Rule.Id)
            .ToList();
        return new AccessCheckOutcome(held.Contains(requestedPermissionId), conflicts);
    }

    public IReadOnlyList<SodRuleInfo> FindViolatedRules(IReadOnlyCollection<int> permissionIds,
        IEnumerable<SodRuleInfo> rules)
    {
        var set = permissionIds as ISet<int> ?? permissionIds.ToHashSet();
        return rules.Where(r => set.Contains(r.PermissionAId) && set.Contains(r.PermissionBId))
            .OrderBy(r => SeverityRank(r.Severity)).ThenBy(r => r.Id).ToList();
    }

    public IDictionary<string, string[]> ValidateNewRule(CreateSodRuleRequest request, ISet<int> knownPermissionIds,
        IEnumerable<SodRuleInfo> existingRules)
    {
        var errors = new Dictionary<string, List<string>>();
        void Add(string field, string message)
        {
            if (!errors.TryGetValue(field, out var list)) errors[field] = list = [];
            list.Add(message);
        }

        if (string.IsNullOrWhiteSpace(request.Name)) Add(nameof(request.Name), "Name is required.");
        else if (request.Name.Length > 150) Add(nameof(request.Name), "Name must be at most 150 characters.");

        if (!Severity.IsValid(request.Severity))
            Add(nameof(request.Severity), $"Severity must be one of: {string.Join(", ", Severity.All)}.");

        if (!knownPermissionIds.Contains(request.PermissionAId))
            Add(nameof(request.PermissionAId), $"Permission {request.PermissionAId} does not exist.");
        if (!knownPermissionIds.Contains(request.PermissionBId))
            Add(nameof(request.PermissionBId), $"Permission {request.PermissionBId} does not exist.");

        if (request.PermissionAId == request.PermissionBId)
            Add(nameof(request.PermissionBId), "A rule needs two different permissions.");
        else if (existingRules.FirstOrDefault(r => r.SamePair(request.PermissionAId, request.PermissionBId)) is { } dup)
            Add(nameof(request.PermissionBId), $"Rule {dup.Id} ('{dup.Name}') already covers this pair.");

        return errors.ToDictionary(e => e.Key, e => e.Value.ToArray());
    }

    private static int SeverityRank(string severity) => severity switch
    {
        Severity.High => 0,
        Severity.Medium => 1,
        _ => 2,
    };
}
