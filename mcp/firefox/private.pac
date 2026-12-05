// The agent's browser reaches public addresses only, like Aurora's web skill:
// loopback (Aurora's own API and debug UI, the other MCP servers), private
// networks, link-local (cloud metadata) and multicast go to a proxy that
// refuses every connection. ./aurora mcp firefox start passes this file to
// the browser it starts; your own Firefox never reads it.
function FindProxyForURL(url, host) {
  var refuse = "PROXY 127.0.0.1:9";
  host = host.toLowerCase().replace(/^\[|\]$/g, "");
  if (host == "localhost" || shExpMatch(host, "*.localhost")) return refuse;
  var ip = dnsResolve(host);
  if (!ip) return refuse;
  if (ip.indexOf(":") >= 0) {
    ip = ip.toLowerCase();
    if (ip == "::" || ip == "::1" || ip.indexOf("::ffff:") == 0 || /^(f[cd]|fe[89ab]|ff)/.test(ip)) return refuse;
    return "DIRECT";
  }
  var blocked = [
    ["0.0.0.0", "255.0.0.0"], ["10.0.0.0", "255.0.0.0"], ["100.64.0.0", "255.192.0.0"],
    ["127.0.0.0", "255.0.0.0"], ["169.254.0.0", "255.255.0.0"], ["172.16.0.0", "255.240.0.0"],
    ["192.168.0.0", "255.255.0.0"], ["224.0.0.0", "224.0.0.0"]
  ];
  for (var i = 0; i < blocked.length; i++) {
    if (isInNet(ip, blocked[i][0], blocked[i][1])) return refuse;
  }
  return "DIRECT";
}
