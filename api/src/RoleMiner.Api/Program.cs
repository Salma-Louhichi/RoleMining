using Microsoft.EntityFrameworkCore;
using RoleMiner.Api.Data;
using RoleMiner.Api.Endpoints;
using RoleMiner.Api.Services;

var builder = WebApplication.CreateBuilder(args);

// The connection string comes from configuration (appsettings / env var ConnectionStrings__Default),
// resolved lazily so tests can point the app at their own container.
builder.Services.AddDbContext<AppDbContext>((sp, options) =>
{
    var connectionString = sp.GetRequiredService<IConfiguration>().GetConnectionString("Default")
        ?? throw new InvalidOperationException("ConnectionStrings:Default is not configured.");
    options.UseSqlServer(connectionString, sql => sql.EnableRetryOnFailure(maxRetryCount: 5));
});
builder.Services.AddSingleton<ISodService, SodService>();
builder.Services.AddProblemDetails();
// malformed JSON bodies are a 400 ProblemDetails, also in Development (where the default is to throw)
builder.Services.Configure<RouteHandlerOptions>(o => o.ThrowOnBadRequest = false);
builder.Services.AddOpenApi(o => o.AddDocumentTransformer((doc, _, _) =>
{
    doc.Info.Title = "RoleMiner API";
    doc.Info.Description = "Role mining results and Segregation of Duties checks for access governance.";
    return Task.CompletedTask;
}));
builder.Services.AddHealthChecks().AddDbContextCheck<AppDbContext>("database");

var app = builder.Build();

if (app.Configuration.GetValue<bool>("Database:MigrateOnStartup"))
{
    using var scope = app.Services.CreateScope();
    await scope.ServiceProvider.GetRequiredService<AppDbContext>().Database.MigrateAsync();
}

app.UseExceptionHandler();
app.UseStatusCodePages();

app.MapOpenApi();
app.UseSwaggerUI(o =>
{
    o.SwaggerEndpoint("/openapi/v1.json", "RoleMiner API v1");
    o.DocumentTitle = "RoleMiner API";
});
app.MapGet("/", () => Results.Redirect("/swagger")).ExcludeFromDescription();
app.MapHealthChecks("/health");

app.MapDirectoryEndpoints();
app.MapMiningEndpoints();
app.MapSodEndpoints();
app.MapReportEndpoints();

app.Run();

public partial class Program;
