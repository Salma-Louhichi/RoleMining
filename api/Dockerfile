FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY global.json ./
COPY src/RoleMiner.Api/RoleMiner.Api.csproj src/RoleMiner.Api/
RUN dotnet restore src/RoleMiner.Api/RoleMiner.Api.csproj
COPY src/RoleMiner.Api/ src/RoleMiner.Api/
RUN dotnet publish src/RoleMiner.Api/RoleMiner.Api.csproj -c Release -o /app --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:10.0
WORKDIR /app
COPY --from=build /app .
USER $APP_UID
ENV ASPNETCORE_HTTP_PORTS=8080
EXPOSE 8080
ENTRYPOINT ["dotnet", "RoleMiner.Api.dll"]
