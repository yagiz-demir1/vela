// Tarayıcı: yazıyla tarif edilen taramayı formüle çevirme (G-640, Yağız 12.12). Gemini (Strateji fikirleriyle aynı
// anahtar) formülü, varsa sektörü ve evreni önerir; sunucu formülü denetler. Formül kutuya yazılır, kullanıcı görür,
// değiştirebilir ve "Tara"ya kendisi basar. Sektör süzgeci elle de seçilebilir.

import { fetchScanSectors, translateScan } from './api.js';
import { $, element, setBoxStatus } from './dom.js';

let sectorsLoaded = false;

export async function loadScanSectors() {
  if (sectorsLoaded) return;
  const select = $('tarama-sektor');
  const data = await fetchScanSectors().catch(() => ({ sectors: [] }));
  for (const name of data.sectors) {
    const option = element('option', '', name);
    option.value = name;
    select.append(option);
  }
  sectorsLoaded = data.sectors.length > 0;
}

function showNote(result) {
  const box = $('tarama-yz-not');
  const parts = [];
  if (result.explanation) parts.push(result.explanation);
  if (result.sector) parts.push(`Sektör süzgeci: ${result.sector}`);
  if (result.universe) parts.push(`Evren: ${result.universe}`);
  if (result.unsupported.length) parts.push(`Formüle çevrilemeyen: ${result.unsupported.join(', ')}`);
  box.textContent = parts.join(' · ');
  box.hidden = parts.length === 0;
}

function selectIfPresent(id, value) {
  const select = $(id);
  if ([...select.options].some((option) => option.value === value)) select.value = value;
}

async function translate() {
  const text = $('tarama-yazi').value.trim();
  if (!text) {
    setBoxStatus('tarama-durum', 'Önce taramayı yazıyla tarif et (ör. hacmi artan, RSI 30 altı bankalar).', 'hata');
    return;
  }
  const button = $('tarama-cevir');
  button.disabled = true;
  $('tarama-yz-not').hidden = true;
  setBoxStatus('tarama-durum', 'Yapay zeka formüle çeviriyor…', 'calisiyor');
  try {
    const result = await translateScan(text);
    await loadScanSectors();
    const input = $('tarama-kosulu');
    input.value = result.formula;
    input.dispatchEvent(new Event('input', { bubbles: true })); // hazır koşul kutucukları bunu elle yazılmış sayar
    selectIfPresent('tarama-sektor', result.sector || '');
    if (result.universe) selectIfPresent('tarama-evren', result.universe);
    showNote(result);
    setBoxStatus('tarama-durum', 'Formül hazır: kontrol et, istersen değiştir, sonra "Tara"ya bas.', 'tamam');
  } catch (error) {
    setBoxStatus('tarama-durum', error.message, 'hata');
  } finally {
    button.disabled = false;
  }
}

export function setupScanNatural() {
  $('tarama-cevir').addEventListener('click', translate);
  $('tarama-yazi').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') translate();
  });
}
