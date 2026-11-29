# Go service compiled to a static binary on distroless (runs as nonroot uid 65532).
ARG GO_VERSION=__GO_VERSION__

FROM golang:${GO_VERSION}-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/app __MAIN_PACKAGE__

FROM gcr.io/distroless/static-debian12:nonroot AS runtime
COPY --from=build /out/app /app
USER 65532:65532
EXPOSE __PORT__
ENTRYPOINT ["/app"]
