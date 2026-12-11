/*
 * Form-definition generator for template.html  (no-op unless the page URL ends with #extract)
 *
 * BINDINGS = what goes where (hand-authored, semantic).
 * Geometry = measured from the rendered layout (never hand-typed), converted to PDF points.
 * Output   = <pre id="anchor-json"> containing the full consolidated form definition; captured by build.ps1 with
 *            msedge --headless --dump-dom "file:///.../template.html#extract"
 */
(function () {
  if (location.hash !== '#extract') return;

  var PT_PER_PX = 0.75, PT_PER_MM = 72 / 25.4;
  var r2 = function (v) { return Math.round(v * 100) / 100; };
  var sheets = Array.prototype.slice.call(document.querySelectorAll('section.sheet'));
  var errors = [];

  function pageOf(el) { for (var i = 0; i < sheets.length; i++) if (sheets[i].contains(el)) return i; return -1; }
  // element rect in PDF points relative to its page's top-left corner
  function box(el) {
    var p = pageOf(el), s = sheets[p].getBoundingClientRect(), r = el.getBoundingClientRect();
    return { page: p, x0: (r.left - s.left) * PT_PER_PX, y0: (r.top - s.top) * PT_PER_PX,
             x1: (r.right - s.left) * PT_PER_PX, y1: (r.bottom - s.top) * PT_PER_PX };
  }
  var mm = function (v) { return v * PT_PER_MM; };
  function rect(x0, y0, x1, y1) { return [r2(x0), r2(y0), r2(x1), r2(y1)]; }
  function inset(b, dx, dy) { return { page: b.page, x0: b.x0 + dx, y0: b.y0 + dy, x1: b.x1 - dx, y1: b.y1 - dy }; }
  function byA(id) { return document.querySelector('[data-a="' + id + '"]'); }
  function byTok(id) { return document.querySelector('[data-tok="' + id + '"]'); }

  // ---------- geometry builders ----------
  function combGeom(el) {
    var cells = [], spans = el.querySelectorAll('span'), b0 = box(el), line = mm(0.22 * 0.968);
    for (var i = 0; i < spans.length; i++) {
      var b = box(spans[i]);
      var x0 = b.x0 + line, x1 = (i === spans.length - 1) ? b.x1 - line : b.x1;
      cells.push(rect(x0, b.y0, x1, b.y1 - line));
    }
    var last = cells[cells.length - 1], first = cells[0];
    return { page: b0.page, rect: rect(first[0], first[1], last[2], last[3]),
             baseline: r2(first[3] - mm(1.0)), cells: cells, max_chars: cells.length };
  }
  function lineGeom(el) {           // dotted leader (.dots) or solid underline (.ul)
    var b = box(el), base;
    if (el.classList.contains('dots')) {
      // measure the real baseline of the dot glyphs: an empty inline-block sits exactly on the baseline
      var probe = document.createElement('span');
      probe.style.cssText = 'display:inline-block;width:0;height:0;vertical-align:baseline';
      el.insertBefore(probe, el.firstChild);
      base = box(probe).y1;
      el.removeChild(probe);
    } else base = b.y1 - mm(0.6);
    // printed labels can run past the start of their leader: start writing after the label's real right edge
    var x0 = b.x0;
    sheets[b.page].querySelectorAll('.t').forEach(function (t) {
      var tb = box(t);
      if (tb.y0 < base && tb.y1 > base - mm(2) && tb.x0 < b.x0 && tb.x1 > x0) x0 = tb.x1;
    });
    return { page: b.page, rect: rect(x0 + mm(1.5), base - mm(4.2), b.x1, base + mm(0.8)), baseline: r2(base) };
  }
  function areaGeom(b) { return { page: b.page, rect: rect(b.x0, b.y0, b.x1, b.y1) }; }
  function afterToken(tok, rightLimitPt, page) { // text area starting just right of a printed label token
    var t = box(byTok(tok)), base = t.y1 - mm(0.9);
    return { page: page, rect: rect(t.x1 + mm(1.5), base - mm(4.0), rightLimitPt, base + mm(0.8)), baseline: r2(base) };
  }

  function geomFor(id) {
    var el = byA(id);
    if (!el) return null;
    if (el.classList.contains('comb')) return combGeom(el);
    if (el.classList.contains('dots') || el.classList.contains('ul')) return lineGeom(el);
    var g = areaGeom(box(el));      // .cb checkbox or .anc area
    if (el.classList.contains('cb') && el.nextElementSibling && el.nextElementSibling.classList.contains('t')) {
      var lb = box(el.nextElementSibling);   // printed option label ("Yes", "No", "Self" ...) - target for underline marks
      g.label_rect = rect(lb.x0, lb.y0, lb.x1, lb.y1);
    }
    return g;
  }

  // ---------- bindings ----------
  // value: template string. {path|formatter}; [[ ... ]] = optional segment, dropped if any placeholder inside is empty.
  // when : {path, op, value?} for checkbox / mark / mask.  op in eq | true | false | am | pm | not_null
  var B = {};
  function add(id, o) { B[id] = o; }
  var cb = function (path, op, value, label) { var w = { path: path, op: op }; if (value !== undefined) w.value = value; return { kind: 'checkbox', when: w, label: label }; };

  // ----- page 1 : Motor claim form (1 of 2)
  add('office_use.date_of_inward', { kind: 'comb', value: '{office_use.date_of_inward|date_ddmmyyyy}', guide: 'DDMMYYYY', filled_by: 'insurer', label: 'Date of inward' });
  add('office_use.claim_number',   { kind: 'comb', value: '{office_use.claim_number|upper}', filled_by: 'insurer', label: 'Claim Number' });
  add('insured.submission_date',   { kind: 'comb', value: '{declaration.date|date_ddmmyyyy}', guide: 'DDMMYYYY', label: 'Date of submisson of Claim Form' });
  add('policy.number',             { kind: 'comb', value: '{policy.number|upper_compact}', label: 'Policy No./Cover Note No.' });
  add('insured.name',              { kind: 'comb', value: '{insured.name|upper}', label: 'Insured Name' });
  [1, 2, 3].forEach(function (n) {
    add('insured.address#' + n, { kind: 'comb', value: '{insured.address|upper}', flow_group: 'insured.address', flow_order: n, label: 'Address for Communication (line ' + n + ')' });
  });
  add('insured.pincode',           { kind: 'comb', value: '{insured.pincode|digits}', label: 'Pincode' });
  add('insured.mobile',            { kind: 'comb', value: '{insured.mobile|digits}', label: 'Mobile Number' });
  add('insured.pan',               { kind: 'comb', value: '{insured.pan|upper_compact}', label: 'PAN Number' });
  add('insured.email',             { kind: 'comb', value: '{insured.email}', label: 'Email' });
  add('policy.other_insurance_details', { kind: 'text', value: '{policy.other_insurance_details|upper}', label: 'Details of other existing insurance policies for the vehicle' });
  add('vehicle.registration_number', { kind: 'comb', value: '{vehicle.registration_number|vehicle_reg}', label: 'Registration No. of insured vehicle' });
  add('vehicle.financier_interest#yes', cb('vehicle.financier_interest', 'true', undefined, "Is there any financier's interest on the insured vehicle - Yes"));
  add('vehicle.financier_interest#no',  cb('vehicle.financier_interest', 'false', undefined, "Is there any financier's interest on the insured vehicle - No"));
  add('accident.date',             { kind: 'comb', value: '{accident.date|date_ddmmyyyy}', guide: 'DDMMYYYY', label: 'Date of Accident/Loss' });
  add('accident.time',             { kind: 'comb', value: '{accident.time|time_hhmm_12h}', guide: 'HHMM', label: 'Time of Accident/Loss (12h)' });
  add('accident.time#am',          { kind: 'mark', when: { path: 'accident.time', op: 'am' }, label: 'am (circle)' });
  add('accident.time#pm',          { kind: 'mark', when: { path: 'accident.time', op: 'pm' }, label: 'pm (circle)' });
  add('accident.place',            { kind: 'text', value: '{accident.place|upper}', shorten_to: 'before_comma', label: 'Place of Accident/Loss' });
  add('accident.narration',        { kind: 'multiline', value: '{accident.narration|upper}', label: 'Narration of cause of Accident/Loss' });
  add('accident.purpose_of_use',   { kind: 'text', value: '{accident.purpose_of_use|upper}', label: 'Purpose of use of vehicle at the time of Accident/Loss' });
  add('accident.goods_carried',    { kind: 'text', value: '{accident.goods_carried|upper}', label: 'Nature and weight of goods carried (for Goods Carrying Vehicle)' });
  add('accident.occupants_count',  { kind: 'comb', value: '{accident.occupants_count|int}', align: 'right', label: 'Number of occupants in the vehicle at the time of accident' });
  add('accident.police.reported#yes', cb('accident.police.reported', 'true', undefined, 'Has the incident been reported to the Police - Yes'));
  add('accident.police.reported#no',  cb('accident.police.reported', 'false', undefined, 'Has the incident been reported to the Police - No'));
  add('accident.police.fir_number', { kind: 'text', value: '{accident.police.fir_number|upper}', label: 'If yes, FIR/GD Entry No.' });
  add('accident.police.fir_date',   { kind: 'comb', value: '{accident.police.fir_date|date_ddmmyyyy}', guide: 'DDMMYYYY', label: 'FIR Date' });
  add('accident.police.station',    { kind: 'text', value: '{accident.police.station|upper}', label: 'Police Station' });
  add('driver.name',               { kind: 'comb', value: '{driver.name|upper}', label: 'Name of driver at time of accident' });
  add('driver.license_expiry',     { kind: 'comb', value: '{driver.license_expiry|date_ddmmyyyy}', guide: 'DDMMYYYY', label: 'Date of Expiry (driving licence)' });
  add('driver.license_number',     { kind: 'comb', value: '{driver.license_number|upper_compact}', label: 'Driving License No.' });
  ['self', 'relative', 'friend', 'paid_driver', 'others'].forEach(function (v) {
    add('driver.relationship#' + v, cb('driver.relationship', 'eq', v, 'Relationship of driver to insured - ' + v));
  });
  add('driver.relationship_other', { kind: 'text', value: '{driver.relationship_other|upper}', label: 'Relationship - Others (Please specify)' });

  // ----- page 2 : Motor claim form (2 of 2)
  add('third_party.has_loss#yes', cb('third_party.has_loss', 'true', undefined, 'Third party death/injury/property damage - Yes'));
  add('third_party.has_loss#no',  cb('third_party.has_loss', 'false', undefined, 'Third party death/injury/property damage - No'));
  var cols = {
    'third_party.occupants':     ['name', 'age', 'gender', 'capacity', 'death', 'injury', 'injury_nature'],
    'third_party.non_occupants': ['name', 'age', 'gender', 'contact', 'death', 'injury', 'injury_nature']
  };
  var colFmt = { name: 'upper', age: 'int', gender: 'upper', capacity: 'upper', contact: '', injury_nature: 'upper' };
  var tableGeom = {};
  Object.keys(cols).forEach(function (tbl) {
    var t = document.querySelector('table[data-table="' + tbl + '"]');
    for (var i = 0; i < 5; i++) {
      var row = t.rows[i + 2];
      cols[tbl].forEach(function (c, ci) {
        var id = tbl + '[' + i + '].' + c, cell = box(row.cells[ci + 1]);
        if (c === 'death' || c === 'injury') {
          add(id, { kind: 'checkbox', when: { path: tbl + '[' + i + '].' + c, op: 'true' }, label: (tbl.indexOf('non') > 0 ? 'Outside vehicle' : 'In vehicle') + ' row ' + (i + 1) + ' - ' + c });
          tableGeom[id] = areaGeom(inset(cell, mm(1), mm(0.6)));
        } else {
          var f = colFmt[c] ? '|' + colFmt[c] : '';
          add(id, { kind: 'text', value: '{' + tbl + '[' + i + '].' + c + f + '}', label: (tbl.indexOf('non') > 0 ? 'Outside vehicle' : 'In vehicle') + ' row ' + (i + 1) + ' - ' + c });
          var base = cell.y1 - mm(1.7);
          tableGeom[id] = { page: cell.page, rect: rect(cell.x0 + mm(1), base - mm(3.8), cell.x1 - mm(1), base + mm(0.9)), baseline: r2(base) };
        }
      });
    }
  });
  add('third_party.notice_served#yes', cb('third_party.notice_served', 'true', undefined, 'Has notice of a third party claim been served - Yes'));
  add('third_party.notice_served#no',  cb('third_party.notice_served', 'false', undefined, 'Has notice of a third party claim been served - No'));
  add('third_party.witnesses',        { kind: 'text', value: '{third_party.witnesses|upper}', label: 'Details of witnesses to the accident' });
  add('third_party.property_damage',  { kind: 'multiline', value: '{third_party.property_damage|upper}', label: 'Third party property damage details' });
  add('declaration.date',      { kind: 'comb', value: '{declaration.date|date_ddmmyyyy}', guide: 'DDMMYYYY', label: 'Declaration Date' });
  add('declaration.place',     { kind: 'text', value: '{declaration.place|upper}', label: 'Declaration Place' });
  add('declaration.signature', { kind: 'image', value: '{signatures.insured_image}', image_height_mm: 9, label: 'Signature of the insured' });

  // ----- page 3 : Satisfaction voucher (V-55)
  add('voucher.policy_number',   { kind: 'text', value: '{policy.number|upper_compact}', label: 'Policy No' });
  add('voucher.claim_number',    { kind: 'text', value: '{office_use.claim_number|upper}', label: 'Claim No' });
  add('voucher.amount_in_words', { kind: 'text', value: '{satisfaction_voucher.amount_in_words|upper}', fallback: ['{satisfaction_voucher.amount|inr_words}'], label: 'a sum of Rupees (in words)' });
  add('voucher.bill_number',     { kind: 'text', value: '{satisfaction_voucher.bill_number|upper}', label: 'in full payment of our Bill No' });
  add('voucher.bill_date',       { kind: 'text', value: '{satisfaction_voucher.bill_date|date_dmy}', label: 'Bill dated' });
  add('voucher.vehicle_number',  { kind: 'text', value: '{vehicle.registration_number|vehicle_reg}', label: 'to Motor Car/Vehicle/Motor Cycle No' });
  add('voucher.repairer_signature', { kind: 'image', value: '{signatures.repairer_image}', filled_by: 'repairer', label: "Repairer's Signature" });
  add('voucher.insured_counter_signature', { kind: 'image', value: '{signatures.insured_image}', image_height_mm: 9, label: "*Insured's Counter Signature" });
  add('voucher.received_from',   { kind: 'text', value: '{satisfaction_voucher.repairer_name|upper}', label: 'I/We hereby acknowledge having received from' });
  add('voucher.vehicle_number_ack', { kind: 'text', value: '{vehicle.registration_number|vehicle_reg}', label: 'my/our Motor Car/Vehicle/Motor Cycle No' });
  add('voucher.amount_figures',  { kind: 'text', value: '{satisfaction_voucher.amount|inr}', label: 'payment of Rs' });
  add('voucher.policy_number_ack', { kind: 'text', value: '{policy.number|upper_compact}', label: 'under its Policy No' });
  add('voucher.accident_day',    { kind: 'text', value: '{accident.date|day_ordinal}', align: 'center', label: 'accident occurred on or about the ... day' });
  add('voucher.accident_month_year', { kind: 'text', value: '{accident.date|month_year}', align: 'center', label: 'accident ... day of (month year)' });
  add('voucher.year_prefix_mask#1', { kind: 'mask', when: { path: 'accident.date', op: 'not_null' }, note: 'White-out the pre-printed "200" year stub; the full year is written by voucher.accident_month_year.', label: '200 (pre-printed year stub)' });
  add('voucher.dated_day',       { kind: 'text', value: '{satisfaction_voucher.date|day_ordinal}', align: 'center', label: 'Dated this ... day' });
  add('voucher.dated_month_year', { kind: 'text', value: '{satisfaction_voucher.date|month_year}', align: 'center', label: 'Dated this ... day of (month year)' });
  add('voucher.year_prefix_mask#2', { kind: 'mask', when: { path: 'satisfaction_voucher.date', op: 'not_null' }, note: 'White-out the pre-printed "200" year stub; the full year is written by voucher.dated_month_year.', label: '200 (pre-printed year stub)' });
  add('voucher.insured_signature', { kind: 'image', value: '{signatures.insured_image}', image_height_mm: 9, label: '* Signature of Insured' });

  // ----- page 4 : Claim intimation (BO Tiruvannamalai)
  var I = [
    ['intimation.owner_name_mobile', 'text', '{insured.name|upper}[[ / {insured.mobile|digits}]]', 'OWNER NAME & MOBILE NO'],
    ['intimation.address', 'multiline', '{insured.address|upper}[[ - {insured.pincode|digits}]]', 'ADDRESS'],
    ['intimation.policy_number_period', 'text', '{policy.number|upper_compact}[[ ({policy.period_from|date_dmy} TO {policy.period_to|date_dmy})]]', 'POLICY NO. & PERIOD'],
    ['intimation.vehicle_registration', 'text', '{vehicle.registration_number|vehicle_reg}', 'VEHICLE REGISTRATION NO'],
    null, // row 5 handled via tokens (DATE / TIME)
    ['intimation.place', 'text', '{accident.place|upper}', 'PLACE OF ACCIDENT/THEFT'],
    ['intimation.description', 'multiline', '{accident.narration|upper}', 'WRITE SHORT DESCRIPTION OF THE ACCIDENT/THEFT'],
    ['intimation.driver_name', 'text', '{driver.name|upper}', 'NAME OF DRIVER AT THE TIME OF ACCIDENT/THEFT'],
    null, // row 9 handled via tokens (police station / FIR / TP)
    ['intimation.date', 'text', '{intimation.date|date_dmy}', 'DATE'],
    ['intimation.signature', 'image', '{signatures.insured_image}', 'SIGNATURE']
  ];
  var it = document.querySelector('table[data-table="intimation"]');
  I.forEach(function (d, i) {
    if (!d) return;
    var o = { kind: d[1], value: d[2], label: d[3] };
    if (d[0] === 'intimation.date') o.fallback = ['{declaration.date|date_dmy}'];
    if (d[1] === 'image') o.image_height_mm = 6;
    add(d[0], o);
    var cell = box(it.rows[i].cells[2]);
    if (d[1] === 'text') {
      var base = (cell.y0 + cell.y1) / 2 + mm(1.4);
      tableGeom[d[0]] = { page: cell.page, rect: rect(cell.x0 + mm(1.5), base - mm(4.0), cell.x1 - mm(1.5), base + mm(0.9)), baseline: r2(base) };
    } else tableGeom[d[0]] = areaGeom(inset(cell, mm(1.5), mm(1.2)));
  });
  var c5 = box(it.rows[4].cells[2]), c9 = box(it.rows[8].cells[2]), tTime = box(byTok('p4_time'));
  add('intimation.accident_date', { kind: 'text', value: '{accident.date|date_dmy}', label: 'DATE OF ACCIDENT/THEFT - DATE' });
  tableGeom['intimation.accident_date'] = afterToken('p4_date', tTime.x0 - mm(3), c5.page);
  add('intimation.accident_time', { kind: 'text', value: '{accident.time|time_12h}', label: 'DATE OF ACCIDENT/THEFT - TIME' });
  tableGeom['intimation.accident_time'] = afterToken('p4_time', c5.x1 - mm(1.5), c5.page);
  add('intimation.police_station', { kind: 'text', value: '{accident.police.station|upper}', label: 'IF FIR FILED - NAME OF POLICE STATION' });
  tableGeom['intimation.police_station'] = afterToken('p4_ps', c9.x1 - mm(1.5), c9.page);
  add('intimation.fir_number', { kind: 'text', value: '{accident.police.fir_number|upper}', label: 'IF FIR FILED - FIR NO' });
  tableGeom['intimation.fir_number'] = afterToken('p4_fir', c9.x1 - mm(1.5), c9.page);
  add('intimation.tp_injury_death', { kind: 'text', value: '{third_party.has_loss|yes_no}', label: 'IF FIR FILED - TP INJURY/DEATH' });
  tableGeom['intimation.tp_injury_death'] = afterToken('p4_tp', c9.x1 - mm(1.5), c9.page);

  // token-based geometry on pages 1 and 3
  var tokGeom = {
    'accident.time#am': 'am', 'accident.time#pm': 'pm',
    'voucher.year_prefix_mask#1': 'year200_1', 'voucher.year_prefix_mask#2': 'year200_2'
  };

  // ---------- default render hints per kind ----------
  var HINTS = {
    comb:      { font_size: 9, align: 'center' },
    text:      { font_size: 9, min_font_size: 6, align: 'left' },
    multiline: { font_size: 9, min_font_size: 6, line_height: 1.2, align: 'left' },
    checkbox:  { mark: 'tick' },
    mark:      { mark: 'ellipse' },
    mask:      { fill: '#FFFFFF' },
    image:     { fit: 'contain', align: 'left' }
  };

  // ---------- assemble ----------
  var anchors = [];
  Object.keys(B).forEach(function (id) {
    var g = tableGeom[id] || (tokGeom[id] ? (function () { var b = box(byTok(tokGeom[id])); return areaGeom(inset(b, -mm(0.6), -mm(0.3))); })() : geomFor(id));
    if (!g) { errors.push('no geometry for ' + id); return; }
    var b = B[id], a = { id: id, page: g.page, kind: b.kind, label: b.label, rect: g.rect };
    if (g.baseline !== undefined && (b.kind === 'text' || b.kind === 'comb')) a.baseline = g.baseline;
    if (g.cells) { a.cells = g.cells; a.max_chars = g.max_chars; }
    if (g.label_rect) a.label_rect = g.label_rect;
    ['value', 'fallback', 'when', 'guide', 'flow_group', 'flow_order', 'filled_by', 'note', 'image_height_mm', 'shorten_to'].forEach(function (k) { if (b[k] !== undefined) a[k] = b[k]; });
    var h = HINTS[b.kind]; Object.keys(h).forEach(function (k) { a[k] = h[k]; });
    if (b.align) a.align = b.align;
    if (b.guide) a.clear_guide = true;   // white-out the printed D/M/Y/H guide letters in a cell before writing its character
    if (b.kind === 'text') a.max_chars = Math.floor((a.rect[2] - a.rect[0]) / (9 * 0.55));
    anchors.push(a);
  });
  // every tagged element must have a binding
  document.querySelectorAll('[data-a]').forEach(function (el) { if (!B[el.dataset.a]) errors.push('unbound element ' + el.dataset.a); });

  var pages = sheets.map(function (s, i) {
    var r = s.getBoundingClientRect();
    return { index: i, width: r2(r.width * PT_PER_PX), height: r2(r.height * PT_PER_PX) };
  });
  // data_schema is hand-maintained inside the definition file; build.ps1 hands the current one in as window.FORM_DATA_SCHEMA
  var dataSchema = window.FORM_DATA_SCHEMA;
  if (!dataSchema) errors.push('FORM_DATA_SCHEMA not provided (run via build.ps1)');
  else { delete dataSchema.$schema; delete dataSchema.$id; }   // embedded, not a standalone document
  var out = {
    $schema: '../../_spec/form_definition.schema.json',
    form_id: 'oriental_insurance.motor_claim_form',
    form_version: '1.0.0',
    vendor: 'The Oriental Insurance Company Ltd.',
    title: 'Motor Claim Form packet (claim form 2 pp, satisfaction voucher V-55, BO Tiruvannamalai claim intimation)',
    sections: {
      template: 'Blank PDF this definition is bound to (filler must verify sha256).',
      data_schema: 'JSON Schema of the claim data (mirrors models.py:MotorClaimForm). Hand-maintained; preserved by the build.',
      kvp_mapping: 'Mapping layer: which reconciled document facts (kvp_pipeline) fill which data_schema field, via which transform. Hand-maintained; preserved by the build.',
      rendering: 'Coordinate system and fill rules shared by all anchors. Generated.',
      anchors: 'Every fillable spot: page, geometry, and which data value goes there. Generated.'
    },
    template: { path: 'document_templates/oriental_motor_claim_form_print.pdf', sha256: '__SHA256__', page_count: pages.length, source: 'source/template.html' },
    data_model: 'models.py:MotorClaimForm',
    data_schema: dataSchema || null,
    kvp_mapping: window.FORM_KVP_MAPPING || null,
    rendering: {},
    anchors: anchors,
    build_errors: errors
  };
  out.rendering = {
    coordinate_system: {
      units: 'pt (1/72 in)', origin: 'top-left of page', y_axis: 'down',
      rect: '[x0, y0, x1, y1] - writable area',
      baseline: 'y of the text baseline for single-line kinds (text, comb)',
      note: 'PyMuPDF (fitz) uses this convention natively. For ReportLab / bottom-left origin use y_rl = page.height - y.'
    },
    pages: pages,
    kinds: {
      comb: 'One character per cell, centred. cells[] = per-character rects (inside the cell borders). Overflow is an error; flow_group spreads one value over several combs by word-wrap in flow_order. clear_guide=true: paint each used cell white (inset ~0.3pt) before writing, to hide printed DDMMYYYY/HHMM guide letters.',
      text: 'Single line on a dotted leader / underline / table cell. Shrink from font_size down to min_font_size, then truncate is an error.',
      multiline: 'Wrapped paragraph inside rect, shrink to min_font_size if needed.',
      checkbox: 'Draw a tick centred in rect when `when` is true. label_rect = the printed option label next to the box (target for underline-style marks required by a business ontology).',
      mark: 'Draw an ellipse around rect when `when` is true (e.g. circle am/pm).',
      mask: 'Paint rect with `fill` when `when` is true (white-out obsolete pre-printed text).',
      image: 'Place image (signature) inside rect, fit contain, bottom-aligned; image_height_mm is the target height. Empty value = leave blank for wet signature.'
    },
    value_syntax: {
      placeholder: '{dotted.path|formatter} - path into the data model, list items as name[0].field',
      optional_segment: '[[ ... ]] - whole segment dropped if any placeholder inside is empty',
      empty_rule: 'If a placeholder outside [[ ]] is empty the anchor is skipped (or the next `fallback` template is tried)'
    },
    when_ops: { 'true': 'value is true', 'false': 'value is false (null is neither)', eq: 'value == when.value', not_null: 'value present', am: 'time < 12:00', pm: 'time >= 12:00' },
    formatters: {
      upper: 'Upper-case', upper_compact: 'Upper-case, remove all whitespace', vehicle_reg: 'Upper-case, remove whitespace, hyphens and dots',
      digits: 'Keep digits only', 'int': 'Integer as plain digits',
      date_ddmmyyyy: 'DDMMYYYY (for DDMMYYYY combs)', date_dmy: 'DD/MM/YYYY',
      time_hhmm_12h: 'HHMM on a 12-hour clock (pair with am/pm marks)', time_12h: 'hh:mm AM/PM',
      day_ordinal: 'Day of month as ordinal, e.g. 4th', month_year: 'Full month name and 4-digit year, e.g. November 2026',
      inr: 'Indian digit grouping with 2 decimals, e.g. 1,25,000.00', inr_words: 'RUPEES ... ONLY in Indian numbering (lakh/crore), upper-case',
      yes_no: 'YES / NO'
    }
  };
  var json = JSON.stringify(out, null, 2).replace(/\[\s+(-?[\d.]+(?:,\s+-?[\d.]+)*)\s+\]/g, function (_, inner) { return '[' + inner.replace(/\s+/g, ' ') + ']'; });
  var pre = document.createElement('pre'); pre.id = 'anchor-json';
  pre.textContent = json;
  document.body.appendChild(pre);
})();
