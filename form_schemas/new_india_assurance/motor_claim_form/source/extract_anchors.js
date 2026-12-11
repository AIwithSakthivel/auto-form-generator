/*
 * Form-definition generator for template.html  (no-op unless the page URL ends with #extract)
 *
 * BINDINGS = what goes where (hand-authored, semantic).
 * Geometry = measured from the rendered layout (never hand-typed), converted to PDF points.
 * Output   = <pre id="anchor-json"> containing the full consolidated form definition; captured by build.ps1 with
 *            msedge --headless --dump-dom "file:///.../template.html#extract"
 *
 * Same generic geometry as the Oriental extractor, plus:
 *   .bx            a box to write in: text sits centred on the box's vertical middle
 *   .ul.nb         an invisible writing line (value written after a label inside a box / after "Bank Name:")
 *   token checkbox a printed "YES / NO" word bound as a checkbox: the word is both rect and label_rect
 *   flow_group on `text` anchors: one value word-wrapped over several lines (printed lines of an address)
 *   size_class     picks a font size from the ontology's render_policy.font_size_by_field (e.g. workshop_address 8pt)
 */
(function () {
  if (location.hash !== '#extract') return;

  var PT_PER_PX = 0.75, PT_PER_MM = 72 / 25.4;
  var r2 = function (v) { return Math.round(v * 100) / 100; };
  var sheets = Array.prototype.slice.call(document.querySelectorAll('section.sheet'));
  var errors = [];

  function pageOf(el) { for (var i = 0; i < sheets.length; i++) if (sheets[i].contains(el)) return i; return -1; }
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
  function lineGeom(el) {            // solid underline (.ul) or invisible writing line (.ul.nb)
    var b = box(el), base = b.y1 - mm(0.6), x0 = b.x0;
    sheets[b.page].querySelectorAll('.t').forEach(function (t) {   // start after a label that runs over the line
      var tb = box(t);
      if (tb.y0 < base && tb.y1 > base - mm(2) && tb.x0 < b.x0 && tb.x1 > x0) x0 = tb.x1;
    });
    return { page: b.page, rect: rect(x0 + mm(1.0), base - mm(4.2), b.x1, base + mm(0.8)), baseline: r2(base) };
  }
  function boxGeom(el) {             // box to write in: inner area, baseline centring 9pt capitals vertically
    var b = inset(box(el), mm(1.0), mm(0.5)), mid = (b.y0 + b.y1) / 2;
    return { page: b.page, rect: rect(b.x0, b.y0, b.x1, b.y1), baseline: r2(mid + mm(1.15)) };
  }
  function areaGeom(b) { return { page: b.page, rect: rect(b.x0, b.y0, b.x1, b.y1) }; }

  function geomFor(id) {
    var el = byA(id);
    if (!el) return null;
    if (el.classList.contains('ul')) return lineGeom(el);
    if (el.classList.contains('bx')) return boxGeom(el);
    return areaGeom(box(el));          // .anc area
  }

  // ---------- bindings ----------
  // value: template string. {path|formatter}; [[ ... ]] = optional segment, dropped if any placeholder inside is empty.
  // when : {path, op, value?} for checkbox / mark / mask.  op in eq | true | false | am | pm | not_null
  var B = {}, tokGeom = {};
  function add(id, o) { B[id] = o; }
  function text(id, value, label, extra) { var o = { kind: 'text', value: value, label: label }; for (var k in extra || {}) o[k] = extra[k]; add(id, o); }
  function yesNoTokens(field, tokYes, tokNo, label) {
    add(field + '#yes', { kind: 'checkbox', when: { path: field, op: 'true' }, label: label + ' - YES' });
    add(field + '#no', { kind: 'checkbox', when: { path: field, op: 'false' }, label: label + ' - NO' });
    tokGeom[field + '#yes'] = tokYes; tokGeom[field + '#no'] = tokNo;
  }
  var INSURER = { filled_by: 'insurer' };
  var PERIOD = '{policy.period_from|date_dmy} TO {policy.period_to|date_dmy}';

  // ----- page 1 : Claim intimation letter
  text('letter.from#1', '{insured.name|upper}', 'From (insured name)');
  [2, 3, 4].forEach(function (n) {
    text('letter.from#' + n, '{insured.address|upper}[[ - {insured.pincode|digits}]]', 'From (address line ' + (n - 1) + ')',
         { flow_group: 'letter.from_address', flow_order: n - 1 });
  });
  text('letter.from#5', 'PH: {insured.mobile|digits}', 'From (mobile)');
  text('letter.date', '{intimation.date|date_dmy}', 'Date', { fallback: ['{declaration.date|date_dmy}'] });
  text('letter.place', '{declaration.place|upper}', 'Place');
  text('letter.time', '{intimation.time|time_12h}', 'Time');
  [1, 2, 3].forEach(function (n) {
    text('letter.to#' + n, '{insurer_office.lines[' + (n - 1) + ']|upper}', 'To - RO / DO / BO (line ' + n + ')');
  });
  text('letter.ref_date', '{intimation.date|date_dmy}', 'Ref. : Claim Intimation on', { fallback: ['{declaration.date|date_dmy}'] });
  text('letter.policy_number', '{policy.number|upper_compact}', 'POLICY NO.');
  text('letter.period_from', '{policy.period_from|date_dmy}', 'PERIOD OF POLICY - FROM');
  text('letter.period_to', '{policy.period_to|date_dmy}', 'PERIOD OF POLICY - TO');
  text('letter.accident_date_dm', '{accident.date|date_dm_slash}', 'DATE OF ACCIDENT (day/month, before the printed "20")', { align: 'right' });
  text('letter.accident_date_yy', '{accident.date|year_yy}', 'DATE OF ACCIDENT (year, after the printed "20")');
  text('letter.accident_time', '{accident.time|time_hm_12h}', 'TIME OF ACCIDENT');
  add('accident.time#am', { kind: 'mark', when: { path: 'accident.time', op: 'am' }, label: 'AM' });
  add('accident.time#pm', { kind: 'mark', when: { path: 'accident.time', op: 'pm' }, label: 'PM' });
  tokGeom['accident.time#am'] = 'p1_am'; tokGeom['accident.time#pm'] = 'p1_pm';
  text('letter.accident_place', '{accident.place|upper}', 'SPOT OF ACCIDENT');
  text('letter.driver_name', '{driver.name|upper}', 'NAME OF THE DRIVER AT THE TIME OF ACCIDENT');
  text('letter.vehicle', '[[{vehicle.make|upper} - ]]{vehicle.registration_number|vehicle_reg}', 'VEHICLE MAKE & REGN. NO.');
  yesNoTokens('accident.police.reported', 'p1_police_yes', 'p1_police_no', 'MATTER REPORTED TO POLICE');
  text('letter.police_station', '{accident.police.station|upper}', 'IF YES, POLICE STATION');
  yesNoTokens('accident.vehicle_at_spot', 'p1_spot_yes', 'p1_spot_no', 'VEHILCE IS STILL AT THE SPOT - PL. ARRANGE SPOT SURVEY');
  text('letter.spot_survey_at', '{accident.spot_survey_at|upper}', 'SPOT SURVEY WAS ARRANGED BY YOUR OFFICE AT');
  add('letter.signature', { kind: 'image', value: '{signatures.insured_image}', image_height_mm: 7, label: 'SIGNATURE OF THE INSURED' });
  text('office_use.received_on', '{office_use.received_on|upper}', 'FOR OFFICE USE - RECEIVED ON', INSURER);
  text('office_use.received_at', '{office_use.received_at|upper}', 'FOR OFFICE USE - AT', INSURER);
  text('office_use.claim_form_issued_by', '{office_use.claim_form_issued_by|upper}', 'FOR OFFICE USE - CLAIM FORM ISSUED BY', INSURER);
  text('office_use.claim_form_issued_on', '{office_use.claim_form_issued_on|upper}', 'FOR OFFICE USE - ON', INSURER);
  text('office_use.surveyor_name', '{office_use.surveyor_name|upper}', 'FOR OFFICE USE - Mr. ... deputed for a spot survey', INSURER);

  // ----- page 2 : Motor own damage claim form (1)
  text('insured.name', '{insured.name|upper}', 'Name of the Insured');
  [1, 2].forEach(function (n) {
    text('insured.address#' + n, '{insured.address|upper}[[ - {insured.pincode|digits}]]', 'Address (line ' + n + ')',
         { flow_group: 'insured.address', flow_order: n });
  });
  text('insured.mobile', '{insured.mobile|digits}', 'Tel. / Mobile No. (Must)');
  text('office_use.claim_number', '{office_use.claim_number|upper}', 'Claim No. / HUB File No.', INSURER);
  text('intimation.date_time', '{intimation.date|date_dmy}[[ {intimation.time|time_12h}]]', 'Date & Time of Intimation',
       { fallback: ['{declaration.date|date_dmy}'] });
  text('policy.number', '{policy.number|upper_compact}', 'Policy / CN No.');
  text('policy.period', PERIOD, 'Period of Insurance');
  text('other_policy.number', '{other_policy.number|upper}', 'Other policy - Policy No.');
  text('other_policy.period', '{other_policy.period|upper}', 'Other policy - Period of Insurance');
  text('other_policy.insurer', '{other_policy.insurer|upper}', 'Other policy - Name of the Insurance Company');
  var vcols = [['vehicle.registration_number', 'text', '{vehicle.registration_number|vehicle_reg}', 'Regd. No.'],
               ['vehicle.make', 'multiline', '{vehicle.make|upper}', 'Make'],
               ['vehicle.mfg_year', 'text', '{vehicle.mfg_year|year}', 'Year'],
               ['vehicle.engine_number', 'text', '{vehicle.engine_number|upper_compact}', 'Engine No.'],
               ['vehicle.chassis_number', 'text', '{vehicle.chassis_number|upper_compact}', 'Chassis No.'],
               ['vehicle.cubic_capacity', 'text', '{vehicle.cubic_capacity|int} CC', 'Cubic/Carrying Capacity']];
  var vt = document.querySelector('table[data-table="vehicle"]'), tableGeom = {};
  vcols.forEach(function (c, i) {
    add(c[0], { kind: c[1], value: c[2], label: 'The insured vehicle - ' + c[3] });
    var cell = inset(box(vt.rows[1].cells[i]), mm(0.8), mm(0.4));
    tableGeom[c[0]] = c[1] === 'text'
      ? { page: cell.page, rect: rect(cell.x0, cell.y0, cell.x1, cell.y1), baseline: r2((cell.y0 + cell.y1) / 2 + mm(1.15)) }
      : areaGeom(cell);
  });
  text('accident.date', '{accident.date|date_dmy}', 'Accident - Date');
  text('accident.time', '{accident.time|time_12h}', 'Accident - Time');
  text('accident.place', '{accident.place|upper}', 'Accident - Place', { shorten_to: 'before_comma' });
  text('accident.pincode', '{accident.pincode|digits}', 'Accident - Pincode');
  text('accident.police.station', '{accident.police.station|upper}', 'Accident - Police Station');
  text('accident.police.fir', '{accident.police.fir_number|upper}[[ / {accident.police.fir_date|date_dmy}]]', 'FIR No. & Date');
  text('accident.police.charges', '{accident.police.charges|upper}', 'Charges u/s');
  text('accident.other_vehicle_number', '{accident.other_vehicle_number|vehicle_reg}', 'In case other Vehicle is involved, specify vehicle No.');
  text('accident.police.complainant', '{accident.police.complainant|upper}', 'Name of the Complainant, who lodged the FIR');
  text('accident.purpose_of_use', '{accident.purpose_of_use|upper}', 'For what purpose was the vehicle being used at the material time ?');
  add('accident.narration', { kind: 'multiline', value: '{accident.narration|upper}', label: 'Brief particulars of the accident' });
  text('accident.police.no_fir_reason', '{accident.police.no_fir_reason|upper}', 'If no FIR is lodged, specify the reasons');
  add('damage.inspection_place', { kind: 'multiline', value: '{damage.inspection_place|upper}', size_class: 'workshop_address',
       label: 'When & Where can the damaged vehicle be inspected' });
  text('damage.repairer_phone', '{damage.repairer_phone|digits}', 'Repairer Ph. No.');
  text('damage.nature', '{damage.nature|upper}', 'Nature of Damage to Vehicle');
  text('policy.idv', '{policy.idv|inr}', 'IDV (Rs)');
  text('damage.estimated_cost', '{damage.estimated_cost|inr}', 'Approximate Estimated Cost of repairs');

  // ----- page 3 : Motor own damage claim form (2)
  text('driver.name', '{driver.name|upper}', 'Driver - Name');
  text('driver.age', '{driver.age|int}', 'Driver - Age');
  ['self', 'paid_driver', 'relation', 'friend'].forEach(function (v) {
    add('driver.relationship#' + v, { kind: 'checkbox', when: { path: 'driver.relationship', op: 'eq', value: v }, label: 'Relationship with Insured - ' + v });
  });
  text('driver.license_number', '{driver.license_number|upper}', 'Driving Licence No.');
  text('driver.badge_number', '{driver.badge_number|upper}', 'Badge No.');
  text('driver.vehicle_classes', '{driver.vehicle_classes|upper}', 'Types of Vehicles Authorised to drive');
  text('driver.issuing_authority', '{driver.issuing_authority|upper}', 'Issuing Authority');
  text('driver.license_expiry', '{driver.license_expiry|date_dmy}', 'Date of Expiry');
  [1, 2, 3, 4].forEach(function (n) {
    text('driver.authorities#' + n, '{driver.authorities[' + (n - 1) + ']|upper}', 'Original Issuing / renewing Authority ' + n);
  });
  text('driver.licence_suspended', '{driver.licence_suspended|yes_no}', 'Whether the Driving Licence is / was suspended');
  text('driver.suspension_reason', '{driver.suspension_reason|upper}', 'Reasons with period of suspension');
  yesNoTokens('private_vehicle.occupants_carried', 'p3_occ_carried_yes', 'p3_occ_carried_no', 'Private vehicle - Occupant(s) / Pillion-Rider(s) carried');
  yesNoTokens('private_vehicle.occupants_injured', 'p3_occ_injured_yes', 'p3_occ_injured_no', 'Private vehicle - Occupant(s) / Pillion-Rider(s) injured / died');
  text('vehicle.laden_weight', '{vehicle.laden_weight|int}', 'Regd. Laden Weight (Kgs)');
  text('vehicle.unladen_weight', '{vehicle.unladen_weight|int}', 'Unladen Weight (Kgs)');
  text('commercial.goods_weight', '{commercial.goods_weight|upper}', 'Weight of Goods carried (or) Empty (Kgs)');
  add('vehicle.permit_type', { kind: 'multiline', value: '{vehicle.permit_type|upper}', label: 'Type of Permit' });
  add('commercial.goods_type', { kind: 'multiline', value: '{commercial.goods_type|upper}', label: 'Type of Goods carried' });
  yesNoTokens('commercial.public_liability_required', 'p3_pl_yes', 'p3_pl_no', 'Whether Public Liability Policy is required (Hazardous Goods)');
  text('accident.occupants_count', '{accident.occupants_count|int}', 'Total No. of Persons travelled at the material time of accident');
  text('vehicle.seating_capacity', '{vehicle.seating_capacity|int}', 'Total permitted seating capacity as per R.C.');
  text('vehicle.use', '{vehicle.use|upper}', 'Whether vehicle was used for - Hire / Own use');
  yesNoTokens('vehicle.trailers_attached', 'p3_trailer_yes', 'p3_trailer_no', 'Whether the vehicle attached with Trailers');
  text('vehicle.trailer_numbers', '{vehicle.trailer_numbers|upper}', 'Trailers - specify No.(s)');
  text('p3.policy_number', '{policy.number|upper_compact}', 'Policy No. (page 3)');
  text('p3.policy_period', PERIOD, 'Period of Insurance (page 3)');
  text('third_party.injured_count', '{third_party.injured_count|int}', 'No. of Injured Persons');
  text('third_party.death_count', '{third_party.death_count|int}', 'No. of Death Persons');
  yesNoTokens('third_party.workman_injured', 'p3_workman_yes', 'p3_workman_no', 'Whether any of your Workman sustained injury/death');
  text('third_party.workman_injured_count', '{third_party.workman_injured_count|int}', 'Workman - Injured');
  text('third_party.workman_death_count', '{third_party.workman_death_count|int}', 'Workman - Death');
  text('third_party.workman_wage', '{third_party.workman_wage|upper}', 'Wage paid to the concerned workman');
  add('third_party.tppd_nature', { kind: 'multiline', value: '{third_party.tppd_nature|upper}', label: 'Nature of damage to TPPD' });
  text('third_party.tppd_cost', '{third_party.tppd_cost|inr}', 'Approximate Cost of TPPD damage (Rs)');
  text('declaration.date', '{declaration.date|date_dmy}', 'Declaration - Date');
  add('declaration.signature', { kind: 'image', value: '{signatures.insured_image}', image_height_mm: 5.5, label: 'Signature of the Insured' });

  // ----- page 4 : Repairers' settlement intimation voucher
  text('voucher.claim_number', '{office_use.claim_number|upper}', 'Claim No.', INSURER);
  text('voucher.insured_name', '{insured.name|upper}', 'Name of the insured');
  text('voucher.repairer_name', '{repair_voucher.repairer_name|upper}', 'Name of the Repairer');
  text('voucher.amount', '{repair_voucher.amount|inr}', 'Received ... a sum of (Rs)');
  text('voucher.vehicle_number', '{vehicle.registration_number|vehicle_reg}', 'Regn. No.');
  text('voucher.satisfaction_date', '{repair_voucher.satisfaction_date|date_dmy}', 'satisfaction voucher given by the insured as above on');
  text('voucher.policy_number', '{policy.number|upper_compact}', 'below under the Policy No.');
  text('voucher.accident_date', '{accident.date|date_dmy}', 'accident which occurred on or about the');
  text('voucher.total_liability', '{repair_voucher.total_liability|inr}', "Total Amount of Insurer's Liability");
  add('voucher.repairer_signature', { kind: 'image', value: '{signatures.repairer_image}', image_height_mm: 7, filled_by: 'repairer', label: 'Signature of The Repairer' });
  text('voucher.place', '{repair_voucher.place|upper}', 'Place');
  text('voucher.date', '{repair_voucher.date|date_dmy}', 'Date');
  text('bank.name', '{bank.name|upper}', 'Bank Name');
  text('bank.branch', '{bank.branch|upper}', 'Branch Name');
  text('bank.account_number', '{bank.account_number|upper_compact}', 'Account No.');
  text('bank.ifsc', '{bank.ifsc|upper_compact}', 'IFSC No.');

  // ----- page 5 : Satisfaction voucher (Form No. AC-10)
  text('ac10.claim_number', '{office_use.claim_number|upper}', 'Claim No.', INSURER);
  text('ac10.received_from', '{repair_voucher.repairer_name|upper}', 'I / We hereby acknowledge having received from');
  text('ac10.vehicle_model', '{vehicle.model|upper}', 'My / our ... Motor Car');
  text('ac10.vehicle_number', '{vehicle.registration_number|vehicle_reg}', 'Motor Car / Vehicle / Cycles No.');
  text('ac10.amount', '{satisfaction_voucher.amount|inr}', 'payment of Rs.');
  text('ac10.policy_number', '{policy.number|upper_compact}', 'under policy No.');
  text('ac10.accident_day', '{accident.date|day_ordinal}', 'accident ... on or about the ... day');
  add('ac10.year_prefix_mask', { kind: 'mask', when: { path: 'accident.date', op: 'not_null' }, label: '200 (pre-printed year stub)',
       note: 'White-out the pre-printed "200" year stub; month and full year are written by ac10.accident_month_year.' });
  tokGeom['ac10.year_prefix_mask'] = 'p5_yr200';
  text('ac10.accident_month_year', '{accident.date|month_year}', 'accident ... day of (month year)');
  text('ac10.place', '{declaration.place|upper}', 'Place');
  text('ac10.dated_day', '{satisfaction_voucher.date|day_ordinal}', 'Dated this ... day');
  text('ac10.dated_month', '{satisfaction_voucher.date|month_name}', 'Dated this ... day of (month)');
  text('ac10.dated_yy', '{satisfaction_voucher.date|year_yy}', 'Dated ... 20 (year)');
  add('ac10.insured_signature', { kind: 'image', value: '{signatures.insured_image}', image_height_mm: 7, label: 'Signature of the Insured' });

  // ---------- default render hints per kind ----------
  var HINTS = {
    text:      { font_size: 9, min_font_size: 6, align: 'center' },
    multiline: { font_size: 9, min_font_size: 6, line_height: 1.2, align: 'center' },
    checkbox:  { mark: 'tick' },
    mark:      { mark: 'underline' },
    mask:      { fill: '#FFFFFF' },
    image:     { fit: 'contain', align: 'left' }
  };

  // ---------- assemble ----------
  var anchors = [];
  Object.keys(B).forEach(function (id) {
    var g = tableGeom[id];
    if (!g && tokGeom[id]) {
      var tok = byTok(tokGeom[id]);
      if (!tok) { errors.push('missing token ' + tokGeom[id] + ' for ' + id); return; }
      var tb = box(tok);
      g = areaGeom(inset(tb, -mm(0.6), -mm(0.3)));
      if (B[id].kind === 'checkbox') g.label_rect = rect(tb.x0, tb.y0, tb.x1, tb.y1);
    }
    if (!g) g = geomFor(id);
    if (!g) { errors.push('no geometry for ' + id); return; }
    var b = B[id], a = { id: id, page: g.page, kind: b.kind, label: b.label, rect: g.rect };
    if (b.kind === 'text') a.baseline = g.baseline !== undefined ? g.baseline : r2((g.rect[1] + g.rect[3]) / 2 + mm(1.15));
    if (g.label_rect) a.label_rect = g.label_rect;
    ['value', 'fallback', 'when', 'flow_group', 'flow_order', 'filled_by', 'note', 'image_height_mm', 'size_class', 'shorten_to'].forEach(function (k) { if (b[k] !== undefined) a[k] = b[k]; });
    var h = HINTS[b.kind]; Object.keys(h).forEach(function (k) { a[k] = h[k]; });
    if (b.align) a.align = b.align;
    if (b.kind === 'text') a.max_chars = Math.floor((a.rect[2] - a.rect[0]) / (9 * 0.55));
    anchors.push(a);
  });
  document.querySelectorAll('[data-a]').forEach(function (el) { if (!B[el.dataset.a]) errors.push('unbound element ' + el.dataset.a); });
  Object.keys(B).forEach(function (id) {
    if (!tableGeom[id] && !tokGeom[id] && !byA(id)) errors.push('binding without element ' + id);
  });

  var pages = sheets.map(function (s, i) {
    var r = s.getBoundingClientRect();
    return { index: i, width: r2(r.width * PT_PER_PX), height: r2(r.height * PT_PER_PX) };
  });
  var dataSchema = window.FORM_DATA_SCHEMA;
  if (!dataSchema) errors.push('FORM_DATA_SCHEMA not provided (run via build.ps1)');
  else { delete dataSchema.$schema; delete dataSchema.$id; }
  var out = {
    $schema: '../../_spec/form_definition.schema.json',
    form_id: 'new_india_assurance.motor_claim_form',
    form_version: '1.0.0',
    vendor: 'The New India Assurance Company Ltd.',
    title: 'Motor claim packet, D.O. Tiruvannamalai (claim intimation letter, motor own damage claim form 2 pp, repairers\' settlement intimation voucher, satisfaction voucher AC-10)',
    sections: {
      template: 'Blank PDF this definition is bound to (filler must verify sha256).',
      data_schema: 'JSON Schema of the claim data (mirrors models.py:NewIndiaMotorClaimForm). Hand-maintained; preserved by the build.',
      kvp_mapping: 'Mapping layer: which reconciled document facts (kvp_pipeline) fill which data_schema field, via which transform. Hand-maintained; preserved by the build.',
      rendering: 'Coordinate system and fill rules shared by all anchors. Generated.',
      anchors: 'Every fillable spot: page, geometry, and which data value goes there. Generated.'
    },
    template: { path: 'document_templates/new_india_assurance_motor_claim_form_print.pdf', sha256: '__SHA256__', page_count: pages.length, source: 'source/template.html', scan: 'document_templates/new_india_2026.pdf' },
    data_model: 'models.py:NewIndiaMotorClaimForm',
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
      baseline: 'y of the text baseline for text anchors',
      note: 'PyMuPDF (fitz) uses this convention natively. For ReportLab / bottom-left origin use y_rl = page.height - y. Page 5 is landscape.'
    },
    pages: pages,
    kinds: {
      text: 'Single line on an underline / in a box. Shrink from font_size down to min_font_size; still too long is an error. flow_group: one value word-wrapped over the group\'s lines in flow_order. align right/left/center.',
      multiline: 'Wrapped paragraph inside rect, shrink to min_font_size if needed.',
      checkbox: 'Mark when `when` is true. label_rect = the printed option word (target for underline-style marks required by a business ontology).',
      mark: 'Mark a printed token (AM / PM) when `when` is true.',
      mask: 'Paint rect with `fill` when `when` is true (white-out obsolete pre-printed text).',
      image: 'Place image (signature) inside rect, fit contain, bottom-aligned. Empty value = leave blank for wet signature.'
    },
    value_syntax: {
      placeholder: '{dotted.path|formatter} - path into the data model, list items as name[0]',
      optional_segment: '[[ ... ]] - whole segment dropped if any placeholder inside is empty',
      empty_rule: 'If a placeholder outside [[ ]] is empty the anchor is skipped (or the next `fallback` template is tried)'
    },
    size_class: 'font size key into the client ontology render_policy.font_size_by_field (e.g. workshop_address = 8 pt)',
    when_ops: { 'true': 'value is true', 'false': 'value is false (null is neither)', eq: 'value == when.value', not_null: 'value present', am: 'time < 12:00', pm: 'time >= 12:00' },
    formatters: {
      upper: 'Upper-case', upper_compact: 'Upper-case, remove all whitespace', vehicle_reg: 'Upper-case, remove whitespace, hyphens and dots',
      digits: 'Keep digits only', 'int': 'Integer as plain digits', year: 'Year (YYYY) of a date or YYYY-MM',
      date_dmy: 'DD/MM/YYYY', date_dm_slash: 'DD/MM/ (before a printed "20")', year_yy: 'Last two digits of the year (after a printed "20")',
      time_12h: 'hh:mm AM/PM', time_hm_12h: 'hh:mm on a 12-hour clock (pair with AM/PM marks)',
      day_ordinal: 'Day of month as ordinal, e.g. 4th', month_name: 'Full month name', month_year: 'Full month name and 4-digit year, e.g. November 2026',
      inr: 'Indian digit grouping with 2 decimals, e.g. 1,25,000.00', yes_no: 'YES / NO'
    }
  };
  var json = JSON.stringify(out, null, 2).replace(/\[\s+(-?[\d.]+(?:,\s+-?[\d.]+)*)\s+\]/g, function (_, inner) { return '[' + inner.replace(/\s+/g, ' ') + ']'; });
  var pre = document.createElement('pre'); pre.id = 'anchor-json';
  pre.textContent = json;
  document.body.appendChild(pre);
})();
