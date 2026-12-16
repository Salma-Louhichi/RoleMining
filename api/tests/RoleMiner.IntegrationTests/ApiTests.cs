using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace RoleMiner.IntegrationTests;

[Collection(ApiCollection.Name)]
public sealed class ApiTests(ApiFixture fx) : IAsyncLifetime
{
    private Seed _seed = null!;
    private HttpClient Client => fx.Client;

    public async Task InitializeAsync() => _seed = await fx.ResetAsync();

    public Task DisposeAsync() => Task.CompletedTask;

    private async Task<JsonNode> GetJson(string url, HttpStatusCode expected = HttpStatusCode.OK)
    {
        var response = await Client.GetAsync(url);
        Assert.Equal(expected, response.StatusCode);
        return JsonNode.Parse(await response.Content.ReadAsStringAsync())!;
    }

    private static async Task<JsonNode> Body(HttpResponseMessage r) =>
        JsonNode.Parse(await r.Content.ReadAsStringAsync())!;

    // -- health & directory ----------------------------------------------------------------------

    [Fact]
    public async Task Health_is_ok_and_checks_the_database()
    {
        var response = await Client.GetAsync("/health");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("Healthy", await response.Content.ReadAsStringAsync());
    }

    [Fact]
    public async Task Users_are_paginated()
    {
        var page1 = await GetJson("/api/users?pageSize=3&page=1");
        var page2 = await GetJson("/api/users?pageSize=3&page=2");

        Assert.Equal(4, page1["totalCount"]!.GetValue<int>());
        Assert.Equal(2, page1["totalPages"]!.GetValue<int>());
        Assert.Equal(3, page1["items"]!.AsArray().Count);
        Assert.Single(page2["items"]!.AsArray());
    }

    [Fact]
    public async Task Users_can_be_filtered_by_department()
    {
        var sales = await GetJson("/api/users?department=Sales");

        var user = Assert.Single(sales["items"]!.AsArray());
        Assert.Equal("sales1", user!["username"]!.GetValue<string>());
        Assert.Equal(1, user["permissionCount"]!.GetValue<int>());
    }

    [Theory]
    [InlineData("/api/users?page=0")]
    [InlineData("/api/users?pageSize=500")]
    public async Task Bad_paging_returns_400_problem_details(string url)
    {
        var response = await Client.GetAsync(url);

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Equal("application/problem+json", response.Content.Headers.ContentType?.MediaType);
    }

    [Fact]
    public async Task User_permissions_are_marked_role_or_direct()
    {
        var body = await GetJson($"/api/users/{_seed.Clerk2}/permissions");

        Assert.Equal(_seed.RunId, body["miningRunId"]!.GetValue<int>());
        var origins = body["permissions"]!.AsArray().ToDictionary(p => p!["code"]!.GetValue<string>(),
            p => p!["origin"]!.GetValue<string>());
        Assert.Equal("role", origins["ERP.vendor.create"]);
        Assert.Equal("direct", origins["ERP.payment.approve"]);
        Assert.Equal(4, origins.Count);
    }

    [Fact]
    public async Task Unknown_user_returns_404_problem()
    {
        var body = await GetJson("/api/users/999999/permissions", HttpStatusCode.NotFound);

        Assert.Equal(404, body["status"]!.GetValue<int>());
        Assert.Equal("User not found", body["title"]!.GetValue<string>());
    }

    [Fact]
    public async Task Permission_catalogue_has_risk_and_holder_count()
    {
        var perms = (await GetJson("/api/permissions")).AsArray();

        Assert.Equal(6, perms.Count);
        var glRead = perms.Single(p => p!["code"]!.GetValue<string>() == "ERP.gl.read")!;
        Assert.Equal(3, glRead["holderCount"]!.GetValue<int>());
        Assert.Equal(1, glRead["riskLevel"]!.GetValue<int>());
    }

    // -- mining runs -------------------------------------------------------------------------------

    [Fact]
    public async Task Mining_runs_list_kpis()
    {
        var run = Assert.Single((await GetJson("/api/mining-runs")).AsArray())!;

        Assert.Equal(0.9, run["coverage"]!.GetValue<double>());
        Assert.Equal(2, run["roleCount"]!.GetValue<int>());
    }

    [Fact]
    public async Task Roles_of_a_run_come_with_members_support_and_toxic_check()
    {
        var roles = (await GetJson($"/api/mining-runs/{_seed.RunId}/roles")).AsArray();

        Assert.Equal(2, roles.Count);
        var clerk = roles.Single(r => r!["id"]!.GetValue<int>() == _seed.ClerkRole)!;
        Assert.Equal(2, clerk["members"]!.AsArray().Count);
        Assert.Empty(clerk["toxicRules"]!.AsArray());

        var toxic = roles.Single(r => r!["id"]!.GetValue<int>() == _seed.ToxicRole)!;
        var rule = Assert.Single(toxic["toxicRules"]!.AsArray())!;
        Assert.Equal(_seed.PaymentRule, rule["id"]!.GetValue<int>());
    }

    [Fact]
    public async Task Unknown_run_returns_404() =>
        await GetJson("/api/mining-runs/999999/roles", HttpStatusCode.NotFound);

    // -- SoD rules and violations -------------------------------------------------------------------

    [Fact]
    public async Task Seeded_violation_is_detected()
    {
        var violations = (await GetJson("/api/sod/violations")).AsArray();

        // clerk2 holds vendor.create + payment.create + payment.approve: two high rules
        Assert.Equal(2, violations.Count);
        Assert.All(violations, v => Assert.Equal("clerk2", v!["username"]!.GetValue<string>()));
    }

    [Fact]
    public async Task Creating_a_rule_makes_its_violation_appear_and_deleting_removes_it()
    {
        var rulesBefore = (await GetJson("/api/sod/rules")).AsArray().Count;
        // clerk1 holds gl.read and vendor.create: a (made-up) rule on that pair must flag clerk1
        var create = await Client.PostAsJsonAsync("/api/sod/rules",
            new { name = "Read GL vs create vendor", permissionAId = _seed.GlRead, permissionBId = _seed.VendorCreate,
                severity = "low" });

        Assert.Equal(HttpStatusCode.Created, create.StatusCode);
        var created = await Body(create);
        var ruleId = created["id"]!.GetValue<int>();
        Assert.Equal("ERP.gl.read", created["permissionACode"]!.GetValue<string>());
        Assert.EndsWith($"/api/sod/rules/{ruleId}", create.Headers.Location!.ToString());
        Assert.Equal(rulesBefore + 1, (await GetJson("/api/sod/rules")).AsArray().Count);

        var low = (await GetJson("/api/sod/violations?severity=low")).AsArray();
        Assert.Equal(["clerk1", "clerk2"], low.Select(v => v!["username"]!.GetValue<string>()).Order());

        var delete = await Client.DeleteAsync($"/api/sod/rules/{ruleId}");
        Assert.Equal(HttpStatusCode.NoContent, delete.StatusCode);
        Assert.Empty((await GetJson("/api/sod/violations?severity=low")).AsArray());
    }

    [Fact]
    public async Task Duplicate_rule_in_reverse_order_is_rejected()
    {
        var response = await Client.PostAsJsonAsync("/api/sod/rules",
            new { name = "dup", permissionAId = _seed.PaymentApprove, permissionBId = _seed.VendorCreate,
                severity = "high" });

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        var errors = (await Body(response))["errors"]!;
        Assert.Contains("already covers", errors["PermissionBId"]![0]!.GetValue<string>());
    }

    [Fact]
    public async Task Invalid_rule_returns_validation_problem_for_each_field()
    {
        var response = await Client.PostAsJsonAsync("/api/sod/rules",
            new { name = "", permissionAId = 999999, permissionBId = 999999, severity = "critical" });

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        var errors = (await Body(response))["errors"]!.AsObject();
        Assert.Equal(["Name", "PermissionAId", "PermissionBId", "Severity"], errors.Select(e => e.Key).Order());
    }

    [Fact]
    public async Task Deleting_unknown_rule_returns_404()
    {
        var response = await Client.DeleteAsync("/api/sod/rules/999999");
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task Bad_severity_filter_returns_400() =>
        await GetJson("/api/sod/violations?severity=urgent", HttpStatusCode.BadRequest);

    // -- preventive what-if check --------------------------------------------------------------------

    [Fact]
    public async Task What_if_check_blocks_a_toxic_grant()
    {
        var response = await Client.PostAsJsonAsync("/api/access-requests/check",
            new { userId = _seed.Clerk, permissionId = _seed.PaymentApprove });

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var body = await Body(response);
        Assert.False(body["allowed"]!.GetValue<bool>());
        Assert.False(body["alreadyHeld"]!.GetValue<bool>());
        var ruleIds = body["conflicts"]!.AsArray().Select(c => c!["ruleId"]!.GetValue<int>()).Order();
        Assert.Equal(new[] { _seed.VendorRule, _seed.PaymentRule }.Order(), ruleIds);
    }

    [Fact]
    public async Task What_if_check_allows_a_safe_grant()
    {
        var response = await Client.PostAsJsonAsync("/api/access-requests/check",
            new { userId = _seed.Sales, permissionId = _seed.GlRead });

        var body = await Body(response);
        Assert.True(body["allowed"]!.GetValue<bool>());
        Assert.Empty(body["conflicts"]!.AsArray());
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task What_if_check_returns_404_for_unknown_user_or_permission(bool unknownUser)
    {
        var response = await Client.PostAsJsonAsync("/api/access-requests/check",
            new { userId = unknownUser ? 999999 : _seed.Clerk, permissionId = unknownUser ? _seed.GlRead : 999999 });

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task Malformed_body_returns_400()
    {
        var response = await Client.PostAsync("/api/access-requests/check",
            new StringContent("{not json", System.Text.Encoding.UTF8, "application/json"));

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    // -- reports & docs ------------------------------------------------------------------------------

    [Fact]
    public async Task Summary_reports_kpis()
    {
        var s = await GetJson("/api/reports/summary");

        Assert.Equal(4, s["users"]!.GetValue<int>());
        Assert.Equal(10, s["grants"]!.GetValue<int>());
        Assert.Equal(2, s["violations"]!.GetValue<int>());
        Assert.Equal(1, s["usersInViolation"]!.GetValue<int>());
        Assert.Equal(2, s["violationsBySeverity"]!["high"]!.GetValue<int>());
        Assert.Equal(0, s["violationsBySeverity"]!["low"]!.GetValue<int>());
        Assert.Equal(0.9, s["lastRun"]!["coverage"]!.GetValue<double>());
    }

    [Fact]
    public async Task OpenApi_document_lists_the_endpoints()
    {
        var doc = await GetJson("/openapi/v1.json");
        var paths = doc["paths"]!.AsObject().Select(p => p.Key).ToList();

        Assert.Contains("/api/access-requests/check", paths);
        Assert.Contains("/api/sod/violations", paths);
        Assert.Equal("RoleMiner API", doc["info"]!["title"]!.GetValue<string>());
    }
}
