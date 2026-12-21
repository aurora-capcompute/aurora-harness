FROM alpine:3.22
RUN apk add --no-cache bash coreutils diffutils fd findutils fzf git grep jq python3 ripgrep sed yq-go \
    && for tool in sh sleep bash git python3 rg jq yq fd fzf; do command -v "$tool" || exit 1; done
WORKDIR /workspace
