/**
 * 라파네 가족 통합 일정 · 공유 저장용 구글 시트 스크립트
 *
 * 구글 시트 > 확장 프로그램 > Apps Script 에 이 파일 전체를 붙여넣고,
 * 아래 FAMILY_CODE 를 가족끼리만 아는 암호로 바꾼 뒤
 * 배포 > 새 배포 > 웹 앱 (실행: 나 / 액세스: 모든 사용자) 로 배포하세요.
 *
 * 시트의 '일정' 탭에 한 줄에 일정 하나씩 쌓입니다.
 * 사람이 보기 쉬운 칸(분류·누가·언제·내용)과, 페이지가 읽는 data 칸이 함께 있어요.
 * 시트에서 줄을 지우면 페이지에서도 사라집니다.
 */
const FAMILY_CODE = '여기에-가족-암호';
const SHEET_NAME = '일정';
const HEAD = ['id', 'key', '분류', '누가', '언제', '내용', '추가한 시각', 'data'];

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(SHEET_NAME);
  if (!sh) {
    sh = ss.insertSheet(SHEET_NAME);
    sh.appendRow(HEAD);
    sh.setFrozenRows(1);
  }
  return sh;
}

function out_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function rows_() {
  const sh = sheet_();
  const n = sh.getLastRow() - 1;
  if (n < 1) return [];
  return sh.getRange(2, 1, n, HEAD.length).getValues();
}

function list_() {
  const items = [];
  rows_().forEach(function (r) {
    if (!r[0] || !r[1]) return;
    let d;
    try { d = JSON.parse(r[7]); } catch (e) { return; }
    d.id = String(r[0]);
    items.push({ key: String(r[1]), item: d });
  });
  return items;
}

// 일정 목록 읽기: ?code=암호
function doGet(e) {
  if ((e.parameter.code || '') !== FAMILY_CODE) return out_({ ok: false, error: 'code' });
  return out_({ ok: true, items: list_() });
}

// 추가: {code, op:'add', adds:[{key, item, label}]} / 삭제: {code, op:'del', id}
function doPost(e) {
  let req;
  try { req = JSON.parse(e.postData.contents); } catch (err) { return out_({ ok: false, error: 'bad' }); }
  if ((req.code || '') !== FAMILY_CODE) return out_({ ok: false, error: 'code' });
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const sh = sheet_();
    const ids = rows_().map(function (r) { return String(r[0]); });
    if (req.op === 'add' && Array.isArray(req.adds)) {
      req.adds.forEach(function (a) {
        if (!a || !a.key || !a.item || !a.item.id) return;
        const id = String(a.item.id);
        if (ids.indexOf(id) >= 0) return;
        const L = a.label || {};
        sh.appendRow([id, a.key, L.cat || '', L.who || '', L.when || '', L.text || '', new Date(), JSON.stringify(a.item)]);
        ids.push(id);
      });
    } else if (req.op === 'del' && req.id) {
      const i = ids.indexOf(String(req.id));
      if (i >= 0) sh.deleteRow(i + 2);
    } else {
      return out_({ ok: false, error: 'bad' });
    }
    return out_({ ok: true, items: list_() });
  } finally {
    lock.releaseLock();
  }
}
