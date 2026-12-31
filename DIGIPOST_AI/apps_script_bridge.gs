/**
 * Google Apps Script Bridge untuk DigiPost AI
 * Fungsi:
 * 1. Menerima file flyer (base64 PNG) dan menyimpannya ke folder Google Drive.
 * 2. Mencatat data postingan (tanggal, topik, caption, status, jadwal, link Drive) ke Google Spreadsheet.
 *
 * Cara Pasang:
 * 1. Buat Google Spreadsheet baru -> beri nama header di baris 1:
 *    Timestamp | Topik | Caption | Status | Jadwal Tayang | Link Gambar Drive
 * 2. Buka menu Extensions -> Apps Script -> paste kode ini.
 * 3. Ganti DRIVE_FOLDER_ID dengan ID folder Google Drive tujuan.
 * 4. Klik Deploy -> New deployment -> Web app (Execute as: Me, Who has access: Anyone).
 * 5. Salin Web App URL (https://script.google.com/macros/s/.../exec) ke .env sebagai GAS_WEB_APP_URL.
 */

const DRIVE_FOLDER_ID = 'GANTI_DENGAN_ID_FOLDER_GOOGLE_DRIVE';

function doPost(e) {
  try {
    const data = JSON.parse(e.postData.contents);
    let driveUrl = data.media_url || '';

    if (data.image_base64 && DRIVE_FOLDER_ID && DRIVE_FOLDER_ID !== 'GANTI_DENGAN_ID_FOLDER_GOOGLE_DRIVE') {
      const folder = DriveApp.getFolderById(DRIVE_FOLDER_ID);
      const blob = Utilities.newBlob(
        Utilities.base64Decode(data.image_base64),
        'image/png',
        data.filename || ('flyer_' + Date.now() + '.png')
      );
      const file = folder.createFile(blob);
      file.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);
      driveUrl = file.getUrl();
    }

    const sheet = SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
    sheet.appendRow([
      new Date(),
      data.topic || '',
      data.caption || '',
      data.status || 'draft',
      data.scheduled_at || '',
      driveUrl
    ]);

    return ContentService
      .createTextOutput(JSON.stringify({ status: 'ok', drive_url: driveUrl }))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ status: 'error', message: String(err) }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}
