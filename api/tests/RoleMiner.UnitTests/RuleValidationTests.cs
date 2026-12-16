using RoleMiner.Api.Dtos;
using RoleMiner.Api.Services;

namespace RoleMiner.UnitTests;

public class RuleValidationTests
{
    private static readonly HashSet<int> Known = [1, 2, 3];
    private static readonly SodRuleInfo[] Existing = [new(7, "Existing rule", 1, 2, "high")];
    private readonly SodService _sut = new();

    private IDictionary<string, string[]> Validate(CreateSodRuleRequest r) => _sut.ValidateNewRule(r, Known, Existing);

    [Fact]
    public void Valid_rule_has_no_errors() =>
        Assert.Empty(Validate(new CreateSodRuleRequest("New rule", 1, 3, "medium")));

    [Theory]
    [InlineData("")]
    [InlineData("   ")]
    public void Name_is_required(string name) =>
        Assert.Contains("Name", Validate(new CreateSodRuleRequest(name, 1, 3, "low")).Keys);

    [Fact]
    public void Name_is_limited_to_150_characters() =>
        Assert.Contains("Name", Validate(new CreateSodRuleRequest(new string('x', 151), 1, 3, "low")).Keys);

    [Theory]
    [InlineData("critical")]
    [InlineData("HIGH")]
    [InlineData(null)]
    public void Severity_must_be_low_medium_or_high(string? severity) =>
        Assert.Contains("Severity", Validate(new CreateSodRuleRequest("r", 1, 3, severity!)).Keys);

    [Fact]
    public void Permissions_must_exist()
    {
        var errors = Validate(new CreateSodRuleRequest("r", 98, 99, "low"));

        Assert.Contains("PermissionAId", errors.Keys);
        Assert.Contains("PermissionBId", errors.Keys);
    }

    [Fact]
    public void Permissions_must_be_different()
    {
        var errors = Validate(new CreateSodRuleRequest("r", 3, 3, "low"));

        Assert.Contains("two different permissions", Assert.Single(errors["PermissionBId"]));
    }

    [Theory]
    [InlineData(1, 2)]
    [InlineData(2, 1)] // the same pair in the other order is still a duplicate
    public void Duplicate_pair_is_rejected_in_either_order(int a, int b)
    {
        var errors = Validate(new CreateSodRuleRequest("dup", a, b, "low"));

        Assert.Contains("Rule 7", Assert.Single(errors["PermissionBId"]));
    }
}
