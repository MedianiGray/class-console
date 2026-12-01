/* 班级操作台 · 进度链接编解码
   把白名单进度压进 URL 片段：不上传服务器、不读对方缓存。
   字段必须与 share_snapshot.py 的 slim payload 保持一致。 */
(function(root){
  "use strict";

  function slim(data, stamp){
    data = data || {};
    return {
      app: "class-console",
      exportedAt: stamp || data.exportedAt || new Date().toISOString(),
      docs: (data.docs || []).map(function(d){
        return {name: d.name || "未命名材料", cat: d.cat || "", time: d.time || "", status: d.status || ""};
      }),
      tasks: (data.tasks || []).map(function(t){
        return {title: t.title || "", scope: t.scope || "全员", deadline: t.deadline || "",
                note: t.note || "", done: !!t.done};
      })
    };
  }

  function encode(text){
    var bytes = new TextEncoder().encode(text), bin = "";
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function decode(s){
    s = String(s || "").replace(/-/g, "+").replace(/_/g, "/");
    while (s.length % 4) s += "=";
    var bin = atob(s), bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }

  function build(baseUrl, data, stamp){
    var payload = slim(data, stamp);
    return String(baseUrl).replace(/#.*$/, "") + "#d=" + encode(JSON.stringify(payload));
  }

  function readHash(hash){
    hash = hash == null ? (location.hash || "") : String(hash);
    if (hash.indexOf("#d=") !== 0) return null;
    try {
      var d = JSON.parse(decode(hash.slice(3)));
      if (!d || !Array.isArray(d.docs) || !Array.isArray(d.tasks)) return null;
      return d;
    } catch (e) { return null; }
  }

  function pageUrl(name){
    var path = location.pathname || "/";
    return location.origin + path.replace(/[^/]*$/, name);
  }

  root.CCShareLink = {slim: slim, encode: encode, decode: decode,
                      build: build, readHash: readHash, pageUrl: pageUrl};
})(window);
