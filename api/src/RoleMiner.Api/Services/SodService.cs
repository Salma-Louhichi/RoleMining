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

    private static int SeverityRank(string severity) => severity switch
    {
        Severity.High => 0,
        Severity.Medium => 1,
        _ => 2,
    };
}
