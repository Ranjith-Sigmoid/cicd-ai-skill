# ASP.NET Core service. .NET 8+ images ship a non-root 'app' user ($APP_UID).
ARG DOTNET_VERSION=__DOTNET_VERSION__

FROM mcr.microsoft.com/dotnet/sdk:${DOTNET_VERSION} AS build
WORKDIR /src
COPY __PROJECT__.csproj ./
RUN dotnet restore __PROJECT__.csproj
COPY . .
RUN dotnet publish __PROJECT__.csproj -c Release -o /out --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:${DOTNET_VERSION} AS runtime
WORKDIR /app
ENV ASPNETCORE_URLS=http://+:__PORT__
COPY --from=build /out ./
USER $APP_UID
EXPOSE __PORT__
ENTRYPOINT ["dotnet", "__PROJECT__.dll"]
