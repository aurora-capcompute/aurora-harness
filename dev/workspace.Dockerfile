FROM alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
RUN apk add --no-cache bash coreutils diffutils fd findutils fzf git grep jq python3 ripgrep sed yq-go \
    && for tool in sh sleep bash git python3 rg jq yq fd fzf; do command -v "$tool" || exit 1; done
WORKDIR /workspace
