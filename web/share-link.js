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

  function encodeBytes(bytes){
    var bin = "";
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function decodeBytes(s){
    s = String(s || "").replace(/-/g, "+").replace(/_/g, "/");
    while (s.length % 4) s += "=";
    var bin = atob(s), bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return bytes;
  }

  function encode(text){ return encodeBytes(new TextEncoder().encode(text)); }

  function decode(s){ return new TextDecoder().decode(decodeBytes(s)); }

  function build(baseUrl, data, stamp){
    var payload = slim(data, stamp);
    return String(baseUrl).replace(/#.*$/, "") + "#d=" + encode(JSON.stringify(payload));
  }

  function dayStart(d){
    d = d ? new Date(d) : new Date();
    if (isNaN(d)) d = new Date();
    return new Date(d.getFullYear(), d.getMonth(), d.getDate());
  }

  function minutesOf(s, base){
    s = String(s || "").trim();
    if (!s) return null;
    var day = dayOf(s, base);
    if (!day) return s;
    var m = s.match(/[ T](\d{1,2}):(\d{2})/);
    var hour = m ? +m[1] : 0, minute = m ? +m[2] : 0;
    return Math.round((dayStart(day) - dayStart(base)) / 60000) + hour * 60 + minute;
  }

  var STATUS_CODE = {"": 0, "待审核": 1, "已归档": 2, "已驳回": 3, "已通过": 4};
  var STATUS_TEXT = ["", "待审核", "已归档", "已驳回", "已通过"];

  /* 二维码专用短字段：文档/任务用数组，时间转相对导出日的分钟或天数。 */
  function compact(data, stamp){
    data = data || {};
    var exportedAt = stamp || data.exportedAt || new Date().toISOString();
    var base = dayStart(dayOf(exportedAt) || new Date());
    var docs = (data.docs || []).map(function(d){
      var status = d.status || "";
      return [d.name || "未命名材料", d.cat || "",
              minutesOf(d.time, base),
              (status in STATUS_CODE) ? STATUS_CODE[status] : status];
    });
    var tasks = (data.tasks || []).map(function(t){
      var day = dayOf(t.deadline, base);
      var offset = day ? Math.round((dayStart(day) - base) / 86400000) : null;
      var raw = String(t.deadline || "");
      return [t.title || "", t.scope || "全员",
              offset !== null ? offset : (raw ? raw : null),
              t.note || "", t.done ? 1 : 0];
    });
    return {v: 3, e: exportedAt, d: docs, t: tasks};
  }

  function fmtDay(d){
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
  }
  function fmtStamp(d){
    return fmtDay(d) + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }

  /* 把短字段还原成页面与话术共用的 docs/tasks；老 #z= 全字段原样返回。 */
  function expand(o){
    if (!o || o.v !== 3 || !Array.isArray(o.d) || !Array.isArray(o.t)) return o;
    var base = dayStart(dayOf(o.e) || new Date());
    var docs = o.d.map(function(a){
      var time = a[2], status = a[3];
      if (typeof time === "number") time = fmtStamp(new Date(base.getTime() + time * 60000));
      else time = time || "";
      if (typeof status === "number") status = STATUS_TEXT[status] || "";
      return {name: a[0] || "未命名材料", cat: a[1] || "", time: time, status: status || ""};
    });
    var tasks = o.t.map(function(a){
      var deadline = a[2];
      if (typeof deadline === "number") {
        var d = new Date(base.getTime());
        d.setDate(d.getDate() + deadline);
        deadline = fmtDay(d);
      } else deadline = deadline || "";
      return {title: a[0] || "", scope: a[1] || "全员", deadline: deadline,
              note: a[3] || "", done: !!a[4]};
    });
    return {app: "class-console", exportedAt: o.e || "", docs: docs, tasks: tasks};
  }

  /* 二维码专用：短字段 + raw deflate + base64url（#z=）。短链接仍用 #d=。 */
  function buildPacked(baseUrl, data, stamp){
    var payload = compact(data, stamp);
    var raw = new TextEncoder().encode(JSON.stringify(payload));
    var packed = (root.pako && root.pako.deflateRaw) ? root.pako.deflateRaw(raw, {level: 9}) : null;
    if (!packed) return build(baseUrl, data, stamp);
    return String(baseUrl).replace(/#.*$/, "") + "#z=" + encodeBytes(packed);
  }

  function readHash(hash){
    hash = hash == null ? (location.hash || "") : String(hash);
    if (hash.indexOf("#z=") === 0) {
      if (!(root.pako && root.pako.inflateRaw)) return null;
      try {
        var raw = root.pako.inflateRaw(decodeBytes(hash.slice(3)));
        var dz = expand(JSON.parse(new TextDecoder().decode(raw)));
        if (!dz || !Array.isArray(dz.docs) || !Array.isArray(dz.tasks)) return null;
        return dz;
      } catch (e) { return null; }
    }
    if (hash.indexOf("#d=") !== 0) return null;
    try {
      var d = expand(JSON.parse(decode(hash.slice(3))));
      if (!d || !Array.isArray(d.docs) || !Array.isArray(d.tasks)) return null;
      return d;
    } catch (e) { return null; }
  }

  function pageUrl(name){
    var path = location.pathname || "/";
    return location.origin + path.replace(/[^/]*$/, name);
  }


  function pad2(n){ return (n < 10 ? "0" : "") + n; }
  function dayOf(s, ref){
    var text = String(s || "").trim();
    var m = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (m) return new Date(+m[1], +m[2] - 1, +m[3]);
    m = text.match(/^(\d{1,2})-(\d{1,2})(?:[ T]|$)/);
    if (!m) return null;
    var base = ref || new Date();
    var month = +m[1], day = +m[2], best = null;
    [base.getFullYear() - 1, base.getFullYear(), base.getFullYear() + 1].forEach(function(y){
      var d = new Date(y, month - 1, day);
      if (d.getMonth() !== month - 1 || d.getDate() !== day) return;
      if (!best || Math.abs(d - base) < Math.abs(best - base)) best = d;
    });
    return best;
  }
  function cnDate(d){
    return (d.getMonth() + 1) + "月" + d.getDate() + "日";
  }
  function weekStart(base){
    var d = base || new Date();
    if (isNaN(d)) d = new Date();
    var off = (d.getDay() + 6) % 7;
    return new Date(d.getFullYear(), d.getMonth(), d.getDate() - off);
  }
  function clip(s, n){
    s = String(s || "").replace(/\s+/g, " ").trim();
    return s.length > n ? s.slice(0, n - 1) + "…" : s;
  }

  /* 一条能直接发群的催交话术：数字按导出当周算，不列名单，链接里带只读进度。 */
  function message(data, url, base){
    data = data || {};
    var docs = data.docs || [], tasks = data.tasks || [];
    var ref = base ? new Date(base) : dayOf(data.exportedAt) || new Date();
    if (isNaN(ref)) ref = new Date();
    var ws = weekStart(ref), we = new Date(ws.getFullYear(), ws.getMonth(), ws.getDate() + 6);
    var refDay = new Date(ref.getFullYear(), ref.getMonth(), ref.getDate());
    var weekDocs = docs.filter(function(d){
      var t = dayOf(d.time, ref); return t && t >= ws && t <= we;
    }).length;
    var open = tasks.filter(function(t){ return !t.done; }).sort(function(a, b){
      return String(a.deadline || "9999") < String(b.deadline || "9999") ? -1 : 1;
    });
    var pending = docs.filter(function(d){ return d.status === "待审核"; }).length;
    var line = "【本周进度】本周交了 " + weekDocs + " 份";
    if (!tasks.length) line += "，台账里还没记任务。";
    else if (!open.length) line += "，任务都清了。";
    else line += "，还有 " + open.length + " 件没交。";
    if (open.length) {
      var near = [];
      open.slice(0, 2).forEach(function(t){
        var dl = dayOf(t.deadline, ref);
        var note = "";
        if (dl) {
          var diff = Math.round((dl - refDay) / 86400000);
          if (diff < 0) note = "（已过期 " + (-diff) + " 天）";
          else if (diff === 0) note = "（今天）";
          else if (diff <= 3) note = "（剩 " + diff + " 天）";
        }
        if (!dl && !t.deadline) return;
        near.push((dl ? cnDate(dl) : String(t.deadline)) + note + " · " + clip(t.title, 24));
      });
      if (near.length) line += "最近截止：" + near.join("；") + "。";
    }
    if (pending) line += "另有 " + pending + " 份材料等审核。";
    line += "名单与附件不在群里发，点开看进度：";
    return line + (url || "");
  }

  root.CCShareLink = {slim: slim, compact: compact, expand: expand, encode: encode, decode: decode,
                      build: build, buildPacked: buildPacked, readHash: readHash, pageUrl: pageUrl,
                      message: message, dayOf: dayOf};
})(window);
