/*
 * Reference filler used ONLY to produce samples/filled_preview.pdf (visual QA of the form definition).
 * It positions values purely from the definition's anchor coordinates (PDF points, top-left origin) on
 * top of template.html, i.e. it does not use any DOM measurement - if the anchors are wrong,
 * the preview is wrong.  The production filler (Python) should implement the same rules:
 *   value templates, [[optional]] segments, formatters, fallback, when-predicates, flow groups.
 * Expects globals: window.FORM_DEFINITION, window.SAMPLE.  Activated by URL hash #preview.
 */
(function () {
  if (location.hash !== '#preview') return;
  var MAP = window.FORM_DEFINITION, DATA = window.SAMPLE;
  var MM_PER_PT = 25.4 / 72, INK = '#0b2a8a';
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

  function get(path) {
    var parts = path.replace(/\[(\d+)\]/g, '.$1').split('.'), v = DATA;
    for (var i = 0; i < parts.length; i++) { if (v === null || v === undefined) return null; v = v[parts[i]]; }
    return v === undefined ? null : v;
  }
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function d(v) { var p = String(v).split('-'); return { y: +p[0], m: +p[1], d: +p[2] }; }
  function t(v) { var p = String(v).split(':'); return { h: +p[0], m: +p[1] }; }
  function ordinal(n) { var s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); }
  function inr(v) {
    var n = Number(v).toFixed(2).split('.'), x = n[0], last3 = x.slice(-3), rest = x.slice(0, -3);
    return (rest ? rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',') + ',' : '') + last3 + '.' + n[1];
  }
  var ONES = ['', 'ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE', 'TEN', 'ELEVEN', 'TWELVE', 'THIRTEEN', 'FOURTEEN', 'FIFTEEN', 'SIXTEEN', 'SEVENTEEN', 'EIGHTEEN', 'NINETEEN'];
  var TENS = ['', '', 'TWENTY', 'THIRTY', 'FORTY', 'FIFTY', 'SIXTY', 'SEVENTY', 'EIGHTY', 'NINETY'];
  function two(n) { return n < 20 ? ONES[n] : TENS[Math.floor(n / 10)] + (n % 10 ? ' ' + ONES[n % 10] : ''); }
  function three(n) { return (n >= 100 ? ONES[Math.floor(n / 100)] + ' HUNDRED' + (n % 100 ? ' ' : '') : '') + (n % 100 ? two(n % 100) : ''); }
  function words(n) {
    if (n === 0) return 'ZERO';
    var out = [], units = [[10000000, 'CRORE'], [100000, 'LAKH'], [1000, 'THOUSAND']];
    units.forEach(function (u) { if (n >= u[0]) { out.push(words(Math.floor(n / u[0])) + ' ' + u[1]); n %= u[0]; } });
    if (n) out.push(three(n));
    return out.join(' ');
  }
  function inrWords(v) {
    var p = Number(v).toFixed(2).split('.'), r = 'RUPEES ' + words(+p[0]);
    if (+p[1]) r += ' AND ' + two(+p[1]) + ' PAISE';
    return r + ' ONLY';
  }
  var F = {
    upper: function (v) { return String(v).toUpperCase(); },
    upper_compact: function (v) { return String(v).toUpperCase().replace(/\s+/g, ''); },
    vehicle_reg: function (v) { return String(v).toUpperCase().replace(/[\s\-.]+/g, ''); },
    digits: function (v) { return String(v).replace(/\D/g, ''); },
    int: function (v) { return String(parseInt(v, 10)); },
    date_ddmmyyyy: function (v) { var x = d(v); return pad(x.d) + pad(x.m) + x.y; },
    date_dmy: function (v) { var x = d(v); return pad(x.d) + '/' + pad(x.m) + '/' + x.y; },
    time_hhmm_12h: function (v) { var x = t(v), h = x.h % 12 || 12; return pad(h) + pad(x.m); },
    time_12h: function (v) { var x = t(v), h = x.h % 12 || 12; return pad(h) + ':' + pad(x.m) + (x.h < 12 ? ' AM' : ' PM'); },
    day_ordinal: function (v) { return ordinal(d(v).d); },
    month_year: function (v) { var x = d(v); return MONTHS[x.m - 1] + ' ' + x.y; },
    inr: inr, inr_words: inrWords,
    yes_no: function (v) { return v ? 'YES' : 'NO'; }
  };
  function render(tpl) {   // returns null if a mandatory placeholder is empty
    var dead = false;
    function sub(s, optional) {
      var bad = false;
      var r = s.replace(/\{([^}|]+)(?:\|([a-z_0-9]+))?\}/g, function (_, p, f) {
        var v = get(p);
        if (v === null || v === '') { bad = true; return ''; }
        return f ? F[f](v) : String(v);
      });
      if (bad && !optional) dead = true;
      return bad ? '' : r;
    }
    var out = tpl.replace(/\[\[(.*?)\]\]/g, function (_, inner) { return sub(inner, true); });
    out = sub(out, false);
    return dead ? null : out;
  }
  function value(a) {
    var v = render(a.value);
    for (var i = 0; v === null && a.fallback && i < a.fallback.length; i++) v = render(a.fallback[i]);
    return v;
  }
  function test(w) {
    var v = get(w.path);
    switch (w.op) {
      case 'true': return v === true;
      case 'false': return v === false;
      case 'eq': return v === w.value;
      case 'not_null': return v !== null && v !== '';
      case 'am': return v !== null && t(v).h < 12;
      case 'pm': return v !== null && t(v).h >= 12;
    }
    return false;
  }
  function wrap(text, widths) {  // greedy word wrap over comb rows of given capacities
    var wordsArr = text.split(/\s+/), lines = widths.map(function () { return ''; }), li = 0;
    wordsArr.forEach(function (w) {
      while (li < widths.length) {
        var cand = lines[li] ? lines[li] + ' ' + w : w;
        if (cand.length <= widths[li]) { lines[li] = cand; return; }
        if (!lines[li]) { lines[li] = w.slice(0, widths[li]); w = w.slice(widths[li]); }
        li++;
      }
    });
    return lines;
  }

  var sheets = document.querySelectorAll('section.sheet');
  function el(page, r, css) {
    var e = document.createElement('div');
    e.style.cssText = 'position:absolute;z-index:10;left:' + r[0] * MM_PER_PT + 'mm;top:' + r[1] * MM_PER_PT + 'mm;width:' + (r[2] - r[0]) * MM_PER_PT + 'mm;height:' + (r[3] - r[1]) * MM_PER_PT + 'mm;' + (css || '');
    sheets[page].appendChild(e); return e;
  }
  var TXT = 'font-family:Arial,Helvetica,sans-serif;color:' + INK + ';';
  function line(page, rect, baseline, s, size, align) {
    var e = el(page, [rect[0], baseline - size * 0.95, rect[2], baseline + size * 0.25], TXT + 'white-space:nowrap;font-size:' + size + 'pt;line-height:' + size * 1.2 + 'pt;text-align:' + (align || 'left'));
    e.textContent = s;
    while (e.scrollWidth > e.clientWidth + 0.5 && size > 5) {   // shrink but keep the baseline fixed
      size -= 0.25;
      e.style.fontSize = size + 'pt'; e.style.lineHeight = size * 1.2 + 'pt';
      e.style.top = (baseline - size * 0.95) * MM_PER_PT + 'mm'; e.style.height = size * 1.2 * MM_PER_PT + 'mm';
    }
  }

  var groups = {};
  MAP.anchors.forEach(function (a) { if (a.flow_group) (groups[a.flow_group] = groups[a.flow_group] || []).push(a); });
  Object.keys(groups).forEach(function (g) {
    var arr = groups[g].sort(function (x, y) { return x.flow_order - y.flow_order; });
    var v = value(arr[0]);
    var lines = v ? wrap(v, arr.map(function (a) { return a.max_chars; })) : [];
    arr.forEach(function (a, i) { a._text = lines[i] || ''; });
  });

  MAP.anchors.forEach(function (a) {
    var r = a.rect;
    if (a.kind === 'comb') {
      var s = a.flow_group ? a._text : value(a);
      if (!s) return;
      s = s.slice(0, a.cells.length);
      var start = a.align === 'right' ? a.cells.length - s.length : 0;
      for (var i = 0; i < s.length; i++) {
        var c = a.cells[start + i];
        if (a.clear_guide) el(a.page, [c[0] + 0.3, c[1] + 0.3, c[2] - 0.3, c[3] - 0.3], 'background:#fff');
        var e = el(a.page, [c[0], c[3] - 10.5, c[2], c[3] + 0.5], TXT + 'font-size:' + a.font_size + 'pt;line-height:11pt;text-align:center;font-weight:bold');
        e.textContent = s[i];
      }
    } else if (a.kind === 'text') {
      var tv = value(a); if (tv) line(a.page, r, a.baseline, tv, a.font_size, a.align);
    } else if (a.kind === 'multiline') {
      var mv = value(a); if (!mv) return;
      var size = a.font_size, m = el(a.page, r, TXT + 'font-size:' + size + 'pt;line-height:' + a.line_height + ';overflow:hidden');
      m.textContent = mv;
      while (m.scrollHeight > m.clientHeight + 0.5 && size > a.min_font_size) { size -= 0.25; m.style.fontSize = size + 'pt'; }
    } else if (a.kind === 'checkbox') {
      if (!test(a.when)) return;
      var e2 = el(a.page, r, TXT + 'display:flex;align-items:center;justify-content:center;font-weight:bold;font-size:' + Math.min(11, (r[3] - r[1]) * 1.15) + 'pt');
      e2.textContent = '✓';
    } else if (a.kind === 'mark') {
      if (test(a.when)) el(a.page, r, 'border:0.9pt solid ' + INK + ';border-radius:50%');
    } else if (a.kind === 'mask') {
      if (test(a.when)) el(a.page, r, 'background:' + a.fill);
    } else if (a.kind === 'image') {
      var iv = value(a);
      var e3 = el(a.page, r, 'border:0.6pt dashed #c0392b;' + TXT + 'color:#c0392b;font-size:6pt;display:flex;align-items:flex-end;padding:1pt');
      e3.textContent = iv ? '' : 'signature: ' + a.id;
    }
  });
})();
