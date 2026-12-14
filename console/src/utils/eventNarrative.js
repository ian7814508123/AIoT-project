import { AlertTriangle, ShieldAlert, Wrench } from 'lucide-react'

export const ROUTE_META = {
  FALLBACK_SAFE: {
    label: '需立即派修',
    shortDesc: '感測數值已隔離停用，請立即安排現場檢修',
    priority: 1,
    cls: 'border-destructive/50 bg-destructive/15 text-destructive-soft',
    icon: ShieldAlert,
  },
  HITL_CONFIRM: {
    label: '請確認現場',
    shortDesc: '數值偏離歷史常態，請對照趨勢圖並標記現場狀況',
    priority: 2,
    cls: 'border-signal/50 bg-signal/15 text-signal-soft',
    icon: Wrench,
  },
  INFO_AUTO_DEGRADE: {
    label: '排程保養',
    shortDesc: '已自動切換備援探頭維持運作，排入例行保養更換即可',
    priority: 3,
    cls: 'border-warning/50 bg-warning/15 text-warning-soft',
    icon: AlertTriangle,
  },
}

const TMR_GROUP_NAMES = {
  SC: '鹽度／電導度三探頭群組（SC1~SC3）',
  ORP: '氧化還原電位三探頭群組（ORP1~ORP3）',
  DO: '溶氧三探頭群組（DO1~DO3）',
  PH: '酸鹼度三探頭群組（pH1~pH3）',
  TEMP: '水溫三探頭群組（Temp1~Temp3）',
}

export function formatDeviceName(device) {
  if (!device) return '未命名感測器'
  if (device.startsWith('TMR:')) {
    const code = device.slice(4).trim()
    return TMR_GROUP_NAMES[code] || `${code} 三探頭備援群組`
  }
  return device
}

export function isGroupDevice(device) {
  return Boolean(device && device.startsWith('TMR:'))
}

/**
 * Converts structured backend decision fields into a 3-part plain-language
 * diagnostic card for field operators, while preserving the raw engineering
 * rationale in the collapsible technical details panel.
 */
export function buildEventNarrative(decision) {
  const raw = decision?.rationale || ''
  const deviceName = formatDeviceName(decision?.device)
  const route = decision?.safety_route || 'HITL_CONFIRM'
  const snap = decision?.evidence_snapshot || {}
  const corr = snap.corroboration_summary || {}

  // 1. Remote node unplanned reboot
  if (raw.includes('非計畫重啟')) {
    const m = raw.match(/由\s*(\d+)\s*跳增至\s*(\d+)/)
    const countText = m ? `（累計開機次數由 ${m[1]} 次增至 ${m[2]} 次）` : ''
    return {
      whatHappened: `${deviceName} 偵測到現場主機發生非預期重新開機${countText}。`,
      possibleCauses: '現場短暫停電／跳電、電源變壓器或接頭接觸不良，或主機看門狗觸發重啟。',
      checklist: [
        '確認配電箱、UPS 或電源供應器是否有跳電紀錄',
        '檢查主機電源接頭與防水接線是否鬆脫受潮',
        '觀察接下來 2 小時是否持續重複重啟',
      ],
      safetyNote: '系統僅記錄重啟事件並提醒查核，不會遠端重設或操作現場設備。',
    }
  }

  // 2. Hard sensor fault: ONLINE_FREEZE / out-of-range / saturation
  if (raw.includes('ONLINE_FREEZE') || raw.includes('感測硬故障')) {
    const isFreeze = raw.includes('ONLINE_FREEZE')
    return {
      whatHappened: isFreeze
        ? `${deviceName} 連續多小時回傳完全相同的數值（讀數凍結無變化），系統已暫停採用此通道。`
        : `${deviceName} 回傳數值超出合理感測範圍或訊號異常，系統已暫停採用此通道。`,
      possibleCauses: isFreeze
        ? '感測探頭當機卡值、訊號線斷線鬆脫、變送器通訊中斷或探頭結垢卡死。'
        : '感測探頭老化損壞、接線短路／斷路，或未定期校正導致數值溢位。',
      checklist: [
        `至現場確認 ${deviceName} 探頭本體與接線端子是否鬆脫或受潮`,
        '檢視現場儀表螢幕讀數是否與後台一致，必要時重啟變送器',
        '若清潔與重新接線後仍無變化，請安排更換備用探頭',
      ],
      safetyNote: '已將此通道隔離不納入後續監測判斷，現場原有保護機制維持正常運作。',
    }
  }

  // 3. TMR multi-probe fault (group divergence)
  if (raw.includes('超過一支探頭異常') || isGroupDevice(decision?.device)) {
    return {
      whatHappened: `${deviceName} 中同時有超過一支探頭異常，或剩餘兩支探頭讀數分歧過大，無法自動決定以哪一支為準。`,
      possibleCauses: '多支探頭同時老化失準、水體環境劇烈變化、清潔保養未同步校正，或共用電源／訊號模組異常。',
      checklist: [
        '攜帶手持式標準儀器至現場量測實際數值，比對三支探頭哪幾支失準',
        '檢查共用電源供應與訊號轉換模組是否正常',
        '完成清潔與校正前，請以現場實測數值與既有保護機制為準',
      ],
      safetyNote: '為避免錯誤數值誤導，系統已禁止自動切換備援並全面隔離此群組。',
    }
  }

  // 4. TMR single-probe outlier (auto-degraded to 2-of-3)
  if (route === 'INFO_AUTO_DEGRADE' || raw.includes('異常離群')) {
    return {
      whatHappened: `${deviceName} 讀數明顯偏離同組另外兩支正常探頭，系統已自動切換改採另外兩支探頭的平均值。`,
      possibleCauses: '單一探頭附著藻類／污垢、局部漂移、接線氧化或探頭壽命將屆。',
      checklist: [
        '目前已有備援探頭維持監測，無須立即停機或緊急搶修',
        `排入近期例行保養時，清潔並重新校正 ${deviceName}`,
        '若校正後仍與同組探頭差距過大，再安排更換探頭',
      ],
      safetyNote: '監測已自動降級為 2 支正常探頭均值；若另兩支也發生分歧將立即轉為隔離保護。',
    }
  }

  // 5. Physics conservation violation (Benson-Krause DO vs DO saturation)
  if (raw.includes('Benson-Krause') || raw.includes('物理守恆違規')) {
    const errPct = corr.abs_error_pct != null ? `${corr.abs_error_pct}%` : null
    const persistH = corr.persist_hours != null ? `${corr.persist_hours} 小時` : null
    return {
      whatHappened: `${deviceName} 與溶氧飽和度、水溫之間的物理換算結果出現不一致${errPct ? `（偏差約 ${errPct}` : ''}${persistH ? `，已持續 ${persistH}）` : errPct ? '）' : ''}。`,
      possibleCauses: '溶氧探頭膜片污染或飄移、溫度補償異常，或水體鹽度／氣壓與預設淡水條件差異較大。',
      checklist: [
        '對照下方趨勢圖，確認溶氧（左軸）與飽和度／水溫（右軸）是否同步變化',
        '檢查溶氧探頭膜片與水溫感測器是否附著泥沙或生物膜',
        '若現場水質正常，請標記為「感測器故障」並安排校正；若水體異常請標記「現場真實異常」',
      ],
      safetyNote: '系統僅提示水質物理檢核異常，現場保護機制維持不變。',
    }
  }

  // 6. Causal residual anomaly (deviation from 7-day baseline)
  if (raw.includes('因果殘差偏離')) {
    const m = raw.match(/實測\s*([-\d.]+)\s*vs\s*因果基準\s*([-\d.]+)/)
    let detail = ''
    if (m) {
      const actual = Number(m[1])
      const base = Number(m[2])
      const dir = actual > base ? '高於' : '低於'
      detail = `（實測 ${actual.toFixed(2)}，明顯${dir}過去同時段基準 ${base.toFixed(2)}）`
    }
    return {
      whatHappened: `${deviceName} 出現明顯偏離過去一週同時段常態的異常波動${detail}。`,
      possibleCauses: '現場確實發生環境／製程事件（如天候變化、設備啟停、作業揚塵）、現場例行保養，或探頭短暫干擾。',
      checklist: [
        '查看下方趨勢圖，確認異常是單點尖峰還是持續偏離',
        '核對該時段現場是否有天候變化、作業活動或設備保養',
        '確認後請於下方點選對應結論（真實異常／感測故障／正常波動／保養中）',
      ],
      safetyNote: '系統僅依歷史走勢提醒人工複核，不直接控制現場設備。',
    }
  }

  // Fallback generic plain-language wrapper
  return {
    whatHappened: raw || `${deviceName} 偵測到異常事件，請檢視趨勢圖與現場狀況。`,
    possibleCauses: '可能為現場環境變化、設備狀態異動或感測器量測異常。',
    checklist: [
      '查看下方異常前後趨勢圖，確認數值變化形態',
      '確認現場設備與環境是否正常，並在下方紀錄查核結果',
    ],
    safetyNote: decision?.fallback || '現場既有保護機制維持正常運作，本系統不直接控制設備。',
  }
}
