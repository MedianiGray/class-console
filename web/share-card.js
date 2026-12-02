/* 班级操作台 · 进度卡片（PNG）
   1080×1440，一张图放本周数字、最近截止和二维码；只画进度，不画姓名学号。
   二维码内容就是 CCShareLink.build() 的只读链接，不经过短链服务。 */
(function(root){
  "use strict";

  var W = 1080, H = 1440;
  var INK = "#1f2328", MUTED = "#6c7076", LINE = "#e0dbd2";
  var CARD = "#fffdf8", BG = "#f7f4ed", GREEN = "#2f6b4f";
  var ORANGE = "#c26a2e", RED = "#aa3e34", WHITE = "#ffffff";

  function font(px, bold){
    return (bold ? "600 " : "400 ") + px + 'px "Microsoft YaHei","PingFang SC","Noto Sans CJK SC","Noto Sans CJK JP",sans-serif';
  }
  function pad2(n){ return (n < 10 ? "0" : "") + n; }
  function short(s, n){
    s = String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    return s.length <= n ? s : s.slice(0, n - 1) + "…";
  }
  function round(ctx, x, y, w, h, r){
    ctx.beginPath();
    ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y); ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r); ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h); ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r); ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }
  function exportDate(data){
    var raw = String((data && data.exportedAt) || "");
    var t = Date.parse(raw);
    return isNaN(t) ? new Date() : new Date(t);
  }
  function exportLabel(data){
    var d = exportDate(data);
    return (d.getMonth() + 1) + "月" + d.getDate() + "日 " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }
  function view(data){
    var ref = exportDate(data);
    var day = new Date(ref.getFullYear(), ref.getMonth(), ref.getDate());
    var off = (day.getDay() + 6) % 7;
    var ws = new Date(day.getFullYear(), day.getMonth(), day.getDate() - off).getTime();
    var we = ws + 6 * 86400000;
    var docs = (data && data.docs) || [], tasks = (data && data.tasks) || [];
    var weekNew = 0, pending = 0, total = docs.length, archived = 0;
    docs.forEach(function(d){
      var t = CCShareLink.dayOf(d.time, ref);
      if (t !== null && t >= ws && t <= we) weekNew++;
      if (d.status === "待审核") pending++;
      if (d.status === "已归档") archived++;
    });
    var open = tasks.filter(function(t){ return !t.done; });
    var due = 0;
    open.forEach(function(t){
      var x = CCShareLink.dayOf(t.deadline, ref);
      if (x !== null && x >= day.getTime() && x <= we) due++;
    });
    open.sort(function(a, b){
      var x = CCShareLink.dayOf(a.deadline, ref), y = CCShareLink.dayOf(b.deadline, ref);
      return (x === null ? Infinity : x) - (y === null ? Infinity : y);
    });
    var near = open.slice(0, 2).map(function(t){
      var x = CCShareLink.dayOf(t.deadline, ref), label = "", note = "", tone = "plain";
      if (x !== null) {
        var d = new Date(x), diff = Math.round((x - day.getTime()) / 86400000);
        label = (d.getMonth() + 1) + "月" + d.getDate() + "日";
        if (diff < 0) { note = "已过期 " + (-diff) + " 天"; tone = "red"; }
        else if (diff === 0) { note = "今天"; tone = "orange"; }
        else { note = "剩 " + diff + " 天"; tone = diff <= 3 ? "orange" : "plain"; }
      } else { label = short(t.deadline || "待定", 12); note = "未定日期"; }
      return {date: label, note: note, tone: tone, title: short(t.title || "未命名任务", 14)};
    });
    var tail = open.length ? "还有 " + open.length + " 件没交" : "任务都清了";
    if (pending) tail += " · 另有 " + pending + " 份等审核";
    return {weekNew: weekNew, due: due, total: total, pending: pending,
            archived: archived, open: open.length, tail: tail, near: near,
            exported: exportLabel(data)};
  }
  function drawQR(ctx, url, px, x, y){
    var qr;
    try {
      qr = qrcode(0, "L"); qr.addData(url); qr.make();
    } catch (e) {
      round(ctx, x, y, px, px, 14); ctx.fillStyle = "#f5f2eb"; ctx.fill();
      ctx.fillStyle = MUTED; ctx.font = font(26, false); ctx.textAlign = "center";
      ctx.fillText("链接过长", x + px / 2, y + px / 2 - 18);
      ctx.fillText("请改用快照", x + px / 2, y + px / 2 + 18);
      ctx.textAlign = "left";
      return false;
    }
    var n = qr.getModuleCount(), quiet = 4, unit = Math.floor(px / (n + quiet * 2));
    var side = unit * (n + quiet * 2);
    var ox = x + Math.floor((px - side) / 2), oy = y + Math.floor((px - side) / 2);
    ctx.fillStyle = WHITE;
    ctx.fillRect(ox, oy, side, side);
    ctx.fillStyle = INK;
    for (var r = 0; r < n; r++) for (var c = 0; c < n; c++) {
      if (qr.isDark(r, c)) ctx.fillRect(ox + (quiet + c) * unit, oy + (quiet + r) * unit, unit, unit);
    }
    return true;
  }

  function draw(canvas, data, url){
    canvas.width = W; canvas.height = H;
    var ctx = canvas.getContext("2d");
    var v = view(data);
    ctx.fillStyle = BG; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = CARD; ctx.strokeStyle = LINE; ctx.lineWidth = 2;
    round(ctx, 48, 48, W - 96, H - 96, 36); ctx.fill(); ctx.stroke();

    ctx.textAlign = "left"; ctx.textBaseline = "top";
    ctx.fillStyle = INK; ctx.font = font(34, true); ctx.fillText("班级操作台", 96, 98);
    ctx.fillStyle = MUTED; ctx.font = font(26, false); ctx.fillText("本周进度 · 只读分享", 96, 146);
    ctx.fillStyle = "#eef3ee"; round(ctx, W - 294, 100, 198, 54, 27); ctx.fill();
    ctx.fillStyle = GREEN; ctx.font = font(22, true); ctx.textAlign = "center";
    ctx.fillText("发群 / 投屏", W - 195, 115);
    ctx.textAlign = "left";

    ctx.fillStyle = MUTED; ctx.font = font(34, false); ctx.fillText("本周交了", 96, 238);
    var num = String(v.weekNew), size = num.length <= 2 ? 150 : 108;
    ctx.fillStyle = GREEN; ctx.font = font(size, true); ctx.fillText(num, 96, 292);
    var nw = ctx.measureText(num).width;
    ctx.font = font(46, true); ctx.fillText("份", 108 + nw, 292 + size * 0.58);
    ctx.fillStyle = INK; ctx.font = font(38, false); ctx.fillText(v.tail, 96, 474);

    var boxes = [["材料总数", v.total, INK], ["待审核", v.pending, ORANGE],
                 ["已归档", v.archived, INK], ["未完成", v.open, GREEN]];
    var bx = 96, by = 540, bw = 426, bh = 170, gap = 15;
    for (var i = 0; i < boxes.length; i++) {
      var x = bx + (i % 2) * (bw + gap), y = by + Math.floor(i / 2) * (bh + gap);
      ctx.fillStyle = "#fbf9f4"; ctx.strokeStyle = LINE; ctx.lineWidth = 2;
      round(ctx, x, y, bw, bh, 22); ctx.fill(); ctx.stroke();
      ctx.fillStyle = MUTED; ctx.font = font(26, false); ctx.fillText(boxes[i][0], x + 28, y + 30);
      ctx.fillStyle = boxes[i][2]; ctx.font = font(70, true); ctx.fillText(String(boxes[i][1]), x + 28, y + 82);
    }

    ctx.fillStyle = INK; ctx.font = font(28, true); ctx.fillText("最近截止", 96, 998);
    ctx.fillStyle = MUTED; ctx.font = font(22, false); ctx.fillText("本周到期 " + v.due + " 件", 300, 1004);
    if (!v.near.length) {
      ctx.fillStyle = MUTED; ctx.font = font(28, false);
      ctx.fillText("台账里没有未完成任务", 96, 1052);
      ctx.fillText("暂时不用催", 96, 1086);
    }
    v.near.forEach(function(row, i){
      var y = 1048 + i * 102, tone = row.tone === "red" ? RED : row.tone === "orange" ? ORANGE : INK;
      ctx.fillStyle = tone; ctx.font = font(30, true); ctx.fillText(row.date, 96, y);
      ctx.font = font(22, true); ctx.fillText(row.note, 236, y + 4);
      ctx.fillStyle = INK; ctx.font = font(27, false); ctx.fillText(row.title, 96, y + 40);
    });

    var qx = W - 96 - 470, qy = 910;
    drawQR(ctx, url, 470, qx, qy);
    ctx.strokeStyle = LINE; ctx.lineWidth = 2; round(ctx, qx - 8, qy - 8, 486, 486, 12); ctx.stroke();
    ctx.fillStyle = INK; ctx.font = font(38, true); ctx.fillText("扫码或长按识别", 96, 1244);
    ctx.fillStyle = MUTED; ctx.font = font(23, false); ctx.fillText("名单与附件不在卡片里", 96, 1300);
    ctx.font = font(20, false); ctx.fillText("导出于 " + v.exported, 96, 1342);
    return canvas;
  }

  function filename(data){
    var d = exportDate(data);
    return "班级进度卡片-" + d.getFullYear() + pad2(d.getMonth() + 1) + pad2(d.getDate()) +
      "-" + pad2(d.getHours()) + pad2(d.getMinutes()) + ".png";
  }

  function download(data, url){
    var canvas = document.createElement("canvas");
    draw(canvas, data, url);
    return new Promise(function(resolve, reject){
      canvas.toBlob(function(blob){
        if (!blob) { reject(new Error("PNG 生成失败")); return; }
        var a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = filename(data);
        document.body.appendChild(a); a.click();
        setTimeout(function(){ URL.revokeObjectURL(a.href); a.remove(); }, 400);
        resolve(a.download);
      }, "image/png");
    });
  }

  root.CCShareCard = {view: view, draw: draw, download: download, filename: filename};
})(window);
