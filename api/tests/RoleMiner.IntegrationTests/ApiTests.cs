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

}
