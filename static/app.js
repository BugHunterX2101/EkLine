import {
  AlgebraScene3D,
  AmbientField3D,
  attach3DTilt,
  attachBackdropParallax,
  parseEquationMeta,
  prefersReducedMotion,
  triggerMasteryBurst,
} from "/static/scene3d.js";

const MAX_LINES = 20;
const MAX_PHOTOS = 2;
const MAX_IMAGE_DIM = 1600;
const SVG_NS = "http://www.w3.org/2000/svg";
const PREFS_KEY = "ekline:prefs:v1";

const VALID_THEMES = new Set(["parchment", "chalkboard", "blueprint"]);
const VALID_LANGS = new Set(["en", "hinglish"]);
const VALID_BG_STYLES = new Set(["atelier", "cosmos", "drafting", "quiet"]);
const VALID_TIME_MOODS = new Set(["auto", "morning", "afternoon", "evening"]);
const VALID_BG_INTENSITIES = new Set(["rich", "subtle"]);

const SCENE_EQ_LABELS = {
  aarav: "x² − 3x − 10 = 0",
  meena: "(x + 3)² = 25",
  correct: "x² − 5x + 6 = 0",
};

const SCENE_EQ_RAW = {
  aarav: "x^2 - 3x - 10 = 0",
  meena: "(x + 3)^2 = 25",
  correct: "x^2 - 5x + 6 = 0",
};

const COPY = {
  en: {
    brandSubtitle: "Class 10 Algebra · Find the broken step",
    newQuestion: "New question",
    fxLabel: "3D FX",
    popoverHeading: "Atmosphere",
    popoverSubheading: "Personalize 3D depth & light",
    popoverStyleTitle: "3D Backdrop Style",
    popoverMoodTitle: "Lighting Mood",
    popoverDepthTitle: "3D Presence",
    bgStyles: {
      atelier: "Atelier",
      cosmos: "Cosmos",
      drafting: "Drafting",
      quiet: "Quiet",
    },
    moods: {
      auto: "Auto",
      morning: "Dawn",
      afternoon: "Studio",
      evening: "Twilight",
    },
    intensities: {
      rich: "Vivid",
      subtle: "Subtle",
    },
    scopePill: "1-variable algebra, zero data saved",
    greetings: {
      morning: "Morning Focus Desk",
      afternoon: "Afternoon Practice",
      evening: "Evening Revision",
    },
    startEyebrow: "Step-by-step checker",
    startHeading: "Show your working. Find the one line that broke.",
    startLead: "Ek Line checks your algebra step by step without giving away the answer.",
    disclosurePrefix: "Honest AI notice: ",
    disclosureBody:
      "An AI reader copies your photo into maths lines and can misread handwriting, so you always review and edit first. Algebra code—not the AI—checks your steps.",
    privacyNote:
      "Please cover or crop out your name and roll number. Photos stay in memory only and are sent to the configured vision provider when uploaded.",
    addPhotos: "Add 1 or 2 photos (JPG, PNG, WebP)",
    photoHint:
      "Flat page, good light, one question — or drop photos here. Large photos are resized in your browser before upload.",
    readPhotos: "Read my photo",
    typeInstead: "Type the lines instead",
    readingPhoto: "Reading your photo...",
    sending: "Checking...",
    stage3dKicker: "Interactive 3D Algebra Model",
    dragHint: "Drag to orbit",
    modeAarav: "Factor Slip",
    modeMeena: "(x + 3)² Tiles",
    modeCorrect: "Balanced Roots",
    stageEqPlaceholder: "Try any equation: e.g. x^2 - 7x + 12 = 0",
    stageCheckBtn: "Check this",
    stageInvalidEq: "Type an equation like x^2 - 5x + 6 = 0",
    session3dUnsupported: "3D curve: linear & quadratic forms",
    zoomInHint: "Click to zoom in",
    zoomOutHint: "Click to zoom out",
    eqKindLinear: "Linear · 1 root",
    eqKindDouble: "Parabola · Double root",
    eqKindReal: "Parabola · 2 roots",
    eqKindComplex: "Parabola · Complex",
    spinPause: "Pause 3D rotation",
    spinPlay: "Resume 3D rotation",
    photosReady: (n) => `${n} ${n === 1 ? "photo" : "photos"} ready`,
    linesCount: (n, max) => `${n} / ${max}`,
    toggleSession3dShow: "3D Graph",
    toggleSession3dHide: "Hide 3D",
    statsLines: (n) => `${n} ${n === 1 ? "line" : "lines"}`,
    statsHolds: (n) => `${n} holds`,
    statsBroke: (n) => `${n} broke`,
    visualInspectHint: "Hover or tap a tile to inspect its area",
    samplesLabel: "Or try a sample student page (no photo needed):",
    sampleAaravName: "Aarav",
    sampleAaravDesc: "Factor sign slip",
    sampleMeenaName: "Meena",
    sampleMeenaDesc: "Squared sum & stuck",
    sampleCorrectName: "Correct work",
    sampleCorrectDesc: "Clean solution",
    previewTitle: "Your page",
    previewChipPhoto: "Photo",
    previewChipSample: "Sample",
    previewTypedNote: "Typed entry (no photo)",
    previewSampleTitle: "Sample notebook page",
    stepper: {
      confirm: "Confirm",
      suspect: "Suspect",
      fix: "Fix",
      prove: "Prove it",
    },
    confirmQuestionLabel: "Question",
    confirmLinesLabel: "Your lines (top to bottom)",
    confirmPrompt: "Is this what you wrote? Fix any line I read wrongly.",
    addLine: "+ Add line",
    unsureLegend:
      "Highlighted signs or symbols looked unclear in the photo — please double-check them.",
    unsureTag: "Check:",
    confirmSubmit: "Yes, that is what I wrote",
    questionTag: "Question",
    instructionTap: "Tap the line you trust least",
    instructionWork: "Your working",
    instructionProve: "Practice question working",
    emptyProveHint: "Write your first step below.",
    labelNumber: "Enter your number",
    placeholderNumber: "e.g. -12",
    labelLine: "Write the next line",
    placeholderLine: "e.g. (x - 5)(x + 2) = 0",
    sendBtn: "Send",
    idkBtn: "I don't know",
    tellMeBtn: "Just tell me",
    endTitle: "Mistake Card",
    statusUnderstood: "Understood",
    statusNotYet: "Not yet",
    lblCanDo: "What you can do",
    lblNotYet: "Not yet",
    lblAskTeacher: "Ask your teacher",
    lblTryNext: "Try next",
    downloadCard: "Download Mistake Card (PNG)",
    startAnother: "Start another question",
    footerPrivacy: "No login, no saved names, photos stay in memory only.",
    footerHelplineLead:
      "Feeling overwhelmed or distressed? Talk to a trusted adult, or call Tele-MANAS (free, 24×7 in India): ",
    footerHelplineTail: ".",
    safetyHelplinePrefix: "Tele-MANAS (India, free 24×7): ",
    safetyHelplineMid: " or ",
    phases: {
      confirm: "Confirm",
      suspect: "Suspect",
      fix: "Fix",
      prove: "Prove it",
      understood: "Understood",
      not_yet: "Not yet",
    },
    marks: {
      holds: "Holds",
      carried: "Carried forward",
      rounded: "Check rounding",
      broke: "Broke here",
    },
    visualCaption: (v, a) => `Area model for (${v} ${a >= 0 ? "+" : "-"} ${Math.abs(a)})²`,
    visualMissing: "missing",
    errTitle: "Could not continue",
    errDismiss: "Dismiss",
    errTooManyPhotos: "You can upload at most 2 photos.",
    errNeedQuestion: "Please enter the question before confirming.",
    errNeedInput: "Please enter a value before sending.",
    err413: "That photo is too large (limit 8 MB / 20 MP). Retake or crop it closer.",
    err415: "Unsupported photo format. Please use JPG, PNG, or WebP (not HEIC).",
    err422Read: "I could not read clear maths there. Retake flat in good light, or type the lines.",
    err429: "Too many active sessions right now. Please wait a moment and try again.",
    err502: "Photo reading failed right now. Try again, or type the lines instead.",
    err404: "This session expired. Start another question.",
    errNetwork: "Network error — could not reach Ek Line. Check your connection and retry.",
  },
  hinglish: {
    brandSubtitle: "Class 10 Algebra · Toota hua step dhoondho",
    newQuestion: "Naya sawaal",
    fxLabel: "3D FX",
    popoverHeading: "Mahaul",
    popoverSubheading: "3D gehraai aur roshni chuno",
    popoverStyleTitle: "3D Backdrop Style",
    popoverMoodTitle: "Roshni ka Mood",
    popoverDepthTitle: "3D Gehraai",
    bgStyles: {
      atelier: "Atelier",
      cosmos: "Cosmos",
      drafting: "Drafting",
      quiet: "Shaant",
    },
    moods: {
      auto: "Auto",
      morning: "Subah",
      afternoon: "Studio",
      evening: "Shaam",
    },
    intensities: {
      rich: "Vivid",
      subtle: "Halka",
    },
    scopePill: "1-variable algebra, koi data save nahi",
    greetings: {
      morning: "Subah Focus Desk",
      afternoon: "Dopahar Practice",
      evening: "Shaam Revision",
    },
    startEyebrow: "Step-by-step checker",
    startHeading: "Apna kaam dikhao. Woh ek line dhoondho jahan galti hui.",
    startLead: "Ek Line tumhara algebra step by step check karta hai, bina seedha answer bataye.",
    disclosurePrefix: "Zaroori AI jaankari: ",
    disclosureBody:
      "Ek AI reader photo se maths lines copy karta hai aur handwriting galat padh sakta hai, isliye pehle tum khud check aur edit karte ho. Steps ko algebra code check karta hai, AI nahi.",
    privacyNote:
      "Apna naam aur roll number chhupa lo ya crop kar do. Photos sirf memory mein rehti hain aur upload karne par vision provider ko bheji jaati hain.",
    addPhotos: "1 ya 2 photo jodo (JPG, PNG, WebP)",
    photoHint:
      "Seedha page, acchi roshni, ek sawaal — ya yahan drop karo. Badi photos browser mein hi chhoti ho jaati hain.",
    readPhotos: "Meri photo padho",
    typeInstead: "Iske badle lines type karo",
    readingPhoto: "Photo padh rahe hain...",
    sending: "Check ho raha hai...",
    stage3dKicker: "Interactive 3D Algebra Model",
    dragHint: "Ghumaane ke liye drag karo",
    modeAarav: "Factor Galti",
    modeMeena: "(x + 3)² Tiles",
    modeCorrect: "Balanced Roots",
    stageEqPlaceholder: "Koi equation try karo: jaise x^2 - 7x + 12 = 0",
    stageCheckBtn: "Check karo",
    stageInvalidEq: "Aisi equation likho: x^2 - 5x + 6 = 0",
    session3dUnsupported: "3D curve: linear aur quadratic ke liye",
    zoomInHint: "Zoom karne ke liye click karo",
    zoomOutHint: "Zoom kam karne ke liye click karo",
    eqKindLinear: "Linear · 1 root",
    eqKindDouble: "Parabola · Double root",
    eqKindReal: "Parabola · 2 roots",
    eqKindComplex: "Parabola · Complex",
    spinPause: "3D ghoomna roko",
    spinPlay: "3D ghoomna chalaao",
    photosReady: (n) => `${n} photo taiyaar`,
    linesCount: (n, max) => `${n} / ${max}`,
    toggleSession3dShow: "3D Graph",
    toggleSession3dHide: "3D Chhupao",
    statsLines: (n) => `${n} ${n === 1 ? "line" : "lines"}`,
    statsHolds: (n) => `${n} sahi`,
    statsBroke: (n) => `${n} galti`,
    visualInspectHint: "Area dekhne ke liye kisi tile par tap ya hover karo",
    samplesLabel: "Ya ek sample student page try karo (photo ki zaroorat nahi):",
    sampleAaravName: "Aarav",
    sampleAaravDesc: "Factor sign ki galti",
    sampleMeenaName: "Meena",
    sampleMeenaDesc: "Squared sum aur atkaav",
    sampleCorrectName: "Sahi kaam",
    sampleCorrectDesc: "Poora sahi hal",
    previewTitle: "Tumhara page",
    previewChipPhoto: "Photo",
    previewChipSample: "Sample",
    previewTypedNote: "Type kiya gaya kaam (bina photo)",
    previewSampleTitle: "Sample notebook page",
    stepper: {
      confirm: "Confirm",
      suspect: "Shaq line",
      fix: "Sudhaaro",
      prove: "Saabit karo",
    },
    confirmQuestionLabel: "Sawaal",
    confirmLinesLabel: "Tumhari lines (upar se neeche)",
    confirmPrompt: "Kya tumne yahi likha hai? Agar kuch galat padha ho toh theek karo.",
    addLine: "+ Line jodo",
    unsureLegend:
      "Highlight kiye gaye signs photo mein saaf nahi dikhe — inhe ek baar dhyan se check karo.",
    unsureTag: "Check karo:",
    confirmSubmit: "Haan, maine yahi likha hai",
    questionTag: "Sawaal",
    instructionTap: "Jis line par sabse kam bharosa hai, us par tap karo",
    instructionWork: "Tumhara kaam",
    instructionProve: "Naye sawaal ka kaam",
    emptyProveHint: "Neeche apna pehla step likho.",
    labelNumber: "Apna number likho",
    placeholderNumber: "jaise -12",
    labelLine: "Agli line likho",
    placeholderLine: "jaise (x - 5)(x + 2) = 0",
    sendBtn: "Bhejo",
    idkBtn: "Mujhe nahi pata",
    tellMeBtn: "Seedha bata do",
    endTitle: "Mistake Card",
    statusUnderstood: "Samajh aa gaya",
    statusNotYet: "Abhi nahi hua",
    lblCanDo: "Abhi kya kar sakte ho",
    lblNotYet: "Abhi kya bacha hai",
    lblAskTeacher: "Teacher se poochho",
    lblTryNext: "Agli baar try karo",
    downloadCard: "Mistake Card save karo (PNG)",
    startAnother: "Naya sawaal shuru karo",
    footerPrivacy: "Koi login nahi, koi naam save nahi, photos sirf memory mein rehti hain.",
    footerHelplineLead:
      "Bahut pareshaan ya udaas lag raha hai? Kisi bharosemand bade se baat karo, ya Tele-MANAS (free, 24×7 India) par call karo: ",
    footerHelplineTail: ".",
    safetyHelplinePrefix: "Tele-MANAS (India, free 24×7): ",
    safetyHelplineMid: " ya ",
    phases: {
      confirm: "Confirm karo",
      suspect: "Shaq wali line",
      fix: "Sudhaaro",
      prove: "Saabit karo",
      understood: "Samajh aa gaya",
      not_yet: "Abhi nahi hua",
    },
    marks: {
      holds: "Sahi hai",
      carried: "Upar se aaya",
      rounded: "Rounding dekho",
      broke: "Yahan galti hai",
    },
    visualCaption: (v, a) => `(${v} ${a >= 0 ? "+" : "-"} ${Math.abs(a)})² ka area diagram`,
    visualMissing: "missing",
    errTitle: "Aage nahi badh sake",
    errDismiss: "Band karo",
    errTooManyPhotos: "Zyada se zyada 2 photos hi daal sakte ho.",
    errNeedQuestion: "Confirm karne se pehle sawaal zaroor likho.",
    errNeedInput: "Bhejne se pehle kuch likho.",
    err413: "Photo bahut badi hai (limit 8 MB / 20 MP). Paas se ya crop karke lo.",
    err415: "Yeh photo format support nahi karta. JPG, PNG ya WebP use karo (HEIC nahi).",
    err422Read: "Is photo mein maths saaf nahi padh sake. Roshni mein seedhi photo lo ya lines type karo.",
    err429: "Abhi bahut saare sessions chal rahe hain. Thodi der ruk kar phir try karo.",
    err502: "Photo abhi padhi nahi ja saki. Phir try karo, ya lines khud type karo.",
    err404: "Yeh session khatam ho gaya. Naya sawaal shuru karo.",
    errNetwork: "Network error — Ek Line se connect nahi ho paaya. Connection check karke retry karo.",
  },
};

const SAMPLE_INFO = {
  aarav: {
    en: "Aarav's page: Solve x² - 3x - 10 = 0 (5 lines)",
    hinglish: "Aarav ka page: x² - 3x - 10 = 0 hal karo (5 lines)",
  },
  meena: {
    en: "Meena's page: Solve (x + 3)² = 25 (4 lines)",
    hinglish: "Meena ka page: (x + 3)² = 25 hal karo (4 lines)",
  },
  correct: {
    en: "Correct student page: Clean quadratic solution",
    hinglish: "Sahi kaam wala page: Poora sahi hal",
  },
};

function loadPreferences() {
  const defaults = {
    v: 1,
    theme: "parchment",
    fx: !prefersReducedMotion(),
    language: "en",
    bgStyle: "atelier",
    timeMood: "auto",
    bgIntensity: "rich",
  };
  try {
    const raw = window.localStorage.getItem(PREFS_KEY);
    if (!raw) return defaults;
    const parsed = JSON.parse(raw);
    if (!parsed || parsed.v !== 1) return defaults;
    return {
      v: 1,
      theme: VALID_THEMES.has(parsed.theme) ? parsed.theme : defaults.theme,
      fx: typeof parsed.fx === "boolean" ? parsed.fx : defaults.fx,
      language: VALID_LANGS.has(parsed.language) ? parsed.language : defaults.language,
      bgStyle: VALID_BG_STYLES.has(parsed.bgStyle) ? parsed.bgStyle : defaults.bgStyle,
      timeMood: VALID_TIME_MOODS.has(parsed.timeMood) ? parsed.timeMood : defaults.timeMood,
      bgIntensity: VALID_BG_INTENSITIES.has(parsed.bgIntensity) ? parsed.bgIntensity : defaults.bgIntensity,
    };
  } catch {
    return defaults;
  }
}

function savePreferences(prefs) {
  try {
    window.localStorage.setItem(
      PREFS_KEY,
      JSON.stringify({
        v: 1,
        theme: prefs.theme,
        fx: prefs.fx,
        language: prefs.language,
        bgStyle: prefs.bgStyle,
        timeMood: prefs.timeMood,
        bgIntensity: prefs.bgIntensity,
      })
    );
  } catch {
    // Ignore storage restriction errors
  }
}

const initialPrefs = loadPreferences();

const state = {
  language: initialPrefs.language,
  theme: initialPrefs.theme,
  fxEnabled: initialPrefs.fx,
  bgStyle: initialPrefs.bgStyle,
  timeMood: initialPrefs.timeMood,
  bgIntensity: initialPrefs.bgIntensity,
  sceneMode: "aarav",
  activeEquation: "x^2 - 3x - 10 = 0",
  heroAutoSpin: true,
  session3dAutoSpin: true,
  session3dOpen: false,
  visualMode: "2d",
  pendingPrefillQuestion: "",
  view: null,
  lastPhase: null,
  lastTutorMessage: "",
  // Working lines shown on the previous render (per session), so only new lines animate in.
  renderedLines: [],
  renderedLinesSession: null,
  busy: false,
  selectedPhotos: [], // [{ file, blob, name, previewUrl }]
  sessionPreviewUrls: [],
  sampleName: null,
  sampleSnapshotLines: [],
  confirmDraftQuestion: "",
  confirmDraftItems: [], // [{ text: string, unsureTokens: string[] }]
};

const el = {
  bgStage: document.getElementById("bg-stage"),
  ambientCanvas: document.getElementById("ambient-3d-canvas"),
  celebrationCanvas: document.getElementById("celebration-canvas"),
  heroCanvas: document.getElementById("hero-3d-canvas"),
  backdropControl: document.getElementById("backdrop-control"),
  btnBackdropMenu: document.getElementById("btn-backdrop-menu"),
  backdropBtnLabel: document.getElementById("backdrop-btn-label"),
  backdropPopover: document.getElementById("backdrop-popover"),
  btnPopoverClose: document.getElementById("btn-popover-close"),
  popoverHeading: document.getElementById("popover-heading"),
  popoverSubheading: document.getElementById("popover-subheading"),
  popoverStyleTitle: document.getElementById("popover-style-title"),
  popoverMoodTitle: document.getElementById("popover-mood-title"),
  popoverDepthTitle: document.getElementById("popover-depth-title"),
  bgStyleChips: Array.from(document.querySelectorAll("[data-bg-style-choice]")),
  moodChips: Array.from(document.querySelectorAll("[data-mood-choice]")),
  intensityChips: Array.from(document.querySelectorAll("[data-intensity-choice]")),
  stage3dKicker: document.getElementById("stage-3d-kicker"),
  stage3dEq: document.getElementById("stage-3d-eq"),
  stage3dHint: document.getElementById("stage-3d-hint"),
  stage3dTelemetry: document.getElementById("stage-3d-telemetry"),
  btnHeroSpin: document.getElementById("btn-hero-spin"),
  btnHeroReset: document.getElementById("btn-hero-reset"),
  stageEqForm: document.getElementById("stage-eq-form"),
  stageEqInput: document.getElementById("stage-eq-input"),
  btnStageCheck: document.getElementById("btn-stage-check"),
  modePills: Array.from(document.querySelectorAll(".mode-pill")),
  modePillAarav: document.getElementById("mode-pill-aarav"),
  modePillMeena: document.getElementById("mode-pill-meena"),
  modePillCorrect: document.getElementById("mode-pill-correct"),

  bgFormulaTl: document.getElementById("bg-formula-tl"),
  bgFormulaTr: document.getElementById("bg-formula-tr"),
  bgFormulaBl: document.getElementById("bg-formula-bl"),
  bgFormulaBr: document.getElementById("bg-formula-br"),
  bgPrismFront: document.getElementById("bg-prism-front"),
  bgPrismRight: document.getElementById("bg-prism-right"),
  bgPrismTop: document.getElementById("bg-prism-top"),
  bgGyroCore: document.getElementById("bg-gyro-core"),
  bgArcParabola: document.getElementById("bg-arc-parabola"),
  sheetLineMark: document.getElementById("sheet-line-mark"),

  studioGreeting: document.getElementById("studio-greeting"),
  scopePill: document.getElementById("scope-pill"),
  brandSubtitle: document.getElementById("brand-subtitle"),
  themeDots: Array.from(document.querySelectorAll(".theme-dot")),
  btnFxToggle: document.getElementById("btn-fx-toggle"),
  fxLabel: document.getElementById("fx-label"),
  langEn: document.getElementById("lang-en"),
  langHinglish: document.getElementById("lang-hinglish"),
  btnResetTop: document.getElementById("btn-reset-top"),

  errorBanner: document.getElementById("error-banner"),
  errorTitle: document.getElementById("error-title"),
  errorText: document.getElementById("error-text"),
  btnErrorFallback: document.getElementById("btn-error-fallback"),
  btnErrorDismiss: document.getElementById("btn-error-dismiss"),

  screenStart: document.getElementById("screen-start"),
  startEyebrow: document.getElementById("start-eyebrow"),
  startHeading: document.getElementById("start-heading"),
  startLead: document.getElementById("start-lead"),
  disclosureText: document.getElementById("disclosure-text"),
  privacyText: document.getElementById("privacy-text"),

  uploadForm: document.getElementById("upload-form"),
  dropzoneBox: document.getElementById("dropzone-box"),
  photoLabel: document.getElementById("photo-label"),
  photoInput: document.getElementById("photo-input"),
  photoHint: document.getElementById("photo-hint"),
  selectedPhotos: document.getElementById("selected-photos"),
  btnReadPhotos: document.getElementById("btn-read-photos"),
  btnTypeInstead: document.getElementById("btn-type-instead"),
  loadingStatus: document.getElementById("loading-status"),
  loadingText: document.getElementById("loading-text"),

  samplesLabel: document.getElementById("samples-label"),
  sampleBtns: Array.from(document.querySelectorAll(".sample-btn")),
  sampleAarav: document.getElementById("sample-aarav"),
  sampleMeena: document.getElementById("sample-meena"),
  sampleCorrect: document.getElementById("sample-correct"),

  screenSession: document.getElementById("screen-session"),
  sessionLayout: document.getElementById("session-layout"),
  stepperItems: Array.from(document.querySelectorAll(".stepper-item")),
  stepLblConfirm: document.getElementById("step-lbl-confirm"),
  stepLblSuspect: document.getElementById("step-lbl-suspect"),
  stepLblFix: document.getElementById("step-lbl-fix"),
  stepLblProve: document.getElementById("step-lbl-prove"),

  previewPane: document.getElementById("preview-pane"),
  previewTitle: document.getElementById("preview-title"),
  previewBadge: document.getElementById("preview-badge"),
  previewBody: document.getElementById("preview-body"),

  phaseBadge: document.getElementById("phase-badge"),
  tutorBanner: document.getElementById("tutor-banner"),
  tutorMessage: document.getElementById("tutor-message"),

  confirmForm: document.getElementById("confirm-form"),
  confirmQuestionLabel: document.getElementById("confirm-question-label"),
  confirmQuestion: document.getElementById("confirm-question"),
  confirmQuestionPretty: document.getElementById("confirm-question-pretty"),
  confirmLinesLabel: document.getElementById("confirm-lines-label"),
  confirmLinesCount: document.getElementById("confirm-lines-count"),
  btnAddLine: document.getElementById("btn-add-line"),
  confirmUnsureHint: document.getElementById("confirm-unsure-hint"),
  confirmLinesList: document.getElementById("confirm-lines-list"),
  btnConfirmSubmit: document.getElementById("btn-confirm-submit"),

  coachingCard: document.getElementById("coaching-card"),
  questionTag: document.getElementById("question-tag"),
  sessionStatsPill: document.getElementById("session-stats-pill"),
  btnToggleSession3d: document.getElementById("btn-toggle-session-3d"),
  session3dDrawer: document.getElementById("session-3d-drawer"),
  session3dEq: document.getElementById("session-3d-eq"),
  session3dHint: document.getElementById("session-3d-hint"),
  btnSession3dSpin: document.getElementById("btn-session-3d-spin"),
  btnSession3dReset: document.getElementById("btn-session-3d-reset"),
  session3dCanvas: document.getElementById("session-3d-canvas"),
  session3dChips: document.getElementById("session-3d-chips"),
  displayQuestion: document.getElementById("display-question"),
  displayQuestionPretty: document.getElementById("display-question-pretty"),
  linesInstruction: document.getElementById("lines-instruction"),
  workingLinesList: document.getElementById("working-lines-list"),

  visualContainer: document.getElementById("visual-container"),
  visualCaption: document.getElementById("visual-caption"),
  btnVisual2d: document.getElementById("btn-visual-2d"),
  btnVisual3d: document.getElementById("btn-visual-3d"),
  visualSvgHost: document.getElementById("visual-svg-host"),
  visual3dStage: document.getElementById("visual-3d-stage"),
  visualTileReadout: document.getElementById("visual-tile-readout"),

  turnForm: document.getElementById("turn-form"),
  turnInputLabel: document.getElementById("turn-input-label"),
  turnInput: document.getElementById("turn-input"),
  turnPrettyPreview: document.getElementById("turn-pretty-preview"),
  btnTurnSubmit: document.getElementById("btn-turn-submit"),
  mathKeypad: document.getElementById("math-keypad"),

  helpActions: document.getElementById("help-actions"),
  btnIdk: document.getElementById("btn-idk"),
  btnTellMe: document.getElementById("btn-tell-me"),

  endCardPanel: document.getElementById("end-card-panel"),
  endStatusPill: document.getElementById("end-status-pill"),
  endCardHeading: document.getElementById("end-card-heading"),
  endCardMeta: document.getElementById("end-card-meta"),
  mistakeCardFields: document.getElementById("mistake-card-fields"),
  lblCanDo: document.getElementById("lbl-can-do"),
  valCanDo: document.getElementById("val-can-do"),
  lblNotYet: document.getElementById("lbl-not-yet"),
  valNotYet: document.getElementById("val-not-yet"),
  lblAskTeacher: document.getElementById("lbl-ask-teacher"),
  valAskTeacher: document.getElementById("val-ask-teacher"),
  lblTryNext: document.getElementById("lbl-try-next"),
  valTryNext: document.getElementById("val-try-next"),
  safetyPauseBox: document.getElementById("safety-pause-box"),
  safetyPauseText: document.getElementById("safety-pause-text"),
  safetyHelplineDetail: document.getElementById("safety-helpline-detail"),
  btnDownloadCard: document.getElementById("btn-download-card"),
  btnStartAnother: document.getElementById("btn-start-another"),

  footerPrivacy: document.getElementById("footer-privacy"),
  footerHelpline: document.getElementById("footer-helpline"),
};

const heroScene = new AlgebraScene3D(el.heroCanvas);
const sessionScene = new AlgebraScene3D(el.session3dCanvas);
sessionScene.setEnabled(false);
const ambientField = new AmbientField3D(el.ambientCanvas);

function t() {
  return COPY[state.language] || COPY.en;
}

function setText(node, value) {
  if (node) {
    node.textContent = value;
  }
}

function setBoldLeadText(container, boldText, restText) {
  const strong = document.createElement("strong");
  strong.textContent = boldText;
  const tail = document.createTextNode(restText);
  container.replaceChildren(strong, tail);
}

function setHelplineFooter(container, lead, code, tail) {
  const leadNode = document.createTextNode(lead);
  const strong = document.createElement("strong");
  strong.textContent = code;
  const tailNode = document.createTextNode(tail);
  container.replaceChildren(leadNode, strong, tailNode);
}

/**
 * Formats ASCII algebra notation into readable Unicode typography for decorative previews
 * without modifying the raw underlying input or E2E text targets.
 */
function formatPrettyMath(raw) {
  if (!raw || typeof raw !== "string") return "";
  return raw
    .trim()
    .replace(/\^2\b/g, "²")
    .replace(/\^3\b/g, "³")
    .replace(/\^4\b/g, "⁴")
    .replace(/sqrt\(/gi, "√(")
    .replace(/\+\/-/g, "±")
    .replace(/\*/g, "·")
    .replace(/(^|[\s(=+-])-\s*(?=[0-9a-zA-Z(√])/g, "$1−")
    .replace(/\s+/g, " ");
}

function updatePrettyPreview(rawValue, previewNode) {
  if (!previewNode) return;
  const trimmed = String(rawValue || "").trim();
  const formatted = formatPrettyMath(trimmed);
  if (!trimmed || formatted === trimmed) {
    previewNode.hidden = true;
    previewNode.textContent = "";
    return;
  }
  previewNode.hidden = false;
  previewNode.textContent = formatted;
}

function getTimeBucket() {
  const hour = new Date().getHours();
  if (hour < 12) return "morning";
  if (hour < 17) return "afternoon";
  return "evening";
}

function resolveEffectiveTimeMood() {
  return state.timeMood === "auto" ? getTimeBucket() : state.timeMood;
}

function applyBackdropPersonalization(emitPulse = false) {
  const dict = t();
  const effectiveMood = resolveEffectiveTimeMood();
  document.documentElement.dataset.bgStyle = state.bgStyle;
  document.documentElement.dataset.timeMood = effectiveMood;
  document.documentElement.dataset.bgIntensity = state.bgIntensity;

  for (const chip of el.bgStyleChips) {
    const active = chip.dataset.bgStyleChoice === state.bgStyle;
    chip.classList.toggle("is-active", active);
    chip.setAttribute("aria-checked", String(active));
    const key = chip.dataset.bgStyleChoice;
    if (key && dict.bgStyles && dict.bgStyles[key]) {
      setText(chip, dict.bgStyles[key]);
    }
  }
  for (const chip of el.moodChips) {
    const active = chip.dataset.moodChoice === state.timeMood;
    chip.classList.toggle("is-active", active);
    chip.setAttribute("aria-checked", String(active));
    const key = chip.dataset.moodChoice;
    if (key && dict.moods && dict.moods[key]) {
      setText(chip, dict.moods[key]);
    }
  }
  for (const chip of el.intensityChips) {
    const active = chip.dataset.intensityChoice === state.bgIntensity;
    chip.classList.toggle("is-active", active);
    chip.setAttribute("aria-checked", String(active));
    const key = chip.dataset.intensityChoice;
    if (key && dict.intensities && dict.intensities[key]) {
      setText(chip, dict.intensities[key]);
    }
  }

  setText(el.backdropBtnLabel, (dict.bgStyles && dict.bgStyles[state.bgStyle]) || "Atelier");
  setText(el.studioGreeting, dict.greetings[effectiveMood]);
  setText(el.popoverHeading, dict.popoverHeading);
  setText(el.popoverSubheading, dict.popoverSubheading);
  setText(el.popoverStyleTitle, dict.popoverStyleTitle);
  setText(el.popoverMoodTitle, dict.popoverMoodTitle);
  setText(el.popoverDepthTitle, dict.popoverDepthTitle);

  ambientField.setBgStyle(state.bgStyle);
  ambientField.setTimeMood(effectiveMood);
  ambientField.setIntensity(state.bgIntensity);
  if (emitPulse) {
    ambientField.triggerPulse(0.95);
  }
  persistPrefs();
}

function setBackdropPopoverOpen(open, restoreFocus = false) {
  if (!el.backdropPopover || !el.btnBackdropMenu) return;
  const shouldOpen = Boolean(open);
  el.backdropPopover.hidden = !shouldOpen;
  el.btnBackdropMenu.setAttribute("aria-expanded", String(shouldOpen));
  if (shouldOpen) {
    const firstActive = el.backdropPopover.querySelector(".choice-chip.is-active");
    if (firstActive && typeof firstActive.focus === "function") {
      firstActive.focus({ preventScroll: true });
    }
  } else if (restoreFocus) {
    el.btnBackdropMenu.focus();
  }
}

function formatShortNum(n) {
  const clean = Math.abs(n) < 1e-6 ? 0 : n;
  const rounded = Math.round(clean * 100) / 100;
  return rounded < 0 ? `−${Math.abs(rounded)}` : String(rounded);
}

function renderTelemetryChips(
  container,
  meta,
  { revealRoots = true, invalidCustom = false, inSession = false } = {}
) {
  if (!container) return;
  const dict = t();
  if (invalidCustom) {
    const span = document.createElement("span");
    span.className = "telemetry-chip";
    span.textContent = inSession ? dict.session3dUnsupported : dict.stageInvalidEq;
    container.replaceChildren(span);
    return;
  }
  if (!meta) return;
  const baseChips = revealRoots
    ? Array.isArray(meta.chips)
      ? meta.chips
      : []
    : Array.isArray(meta.safeChips)
      ? meta.safeChips
      : [];
  const kindLabel =
    meta.degree === 1
      ? dict.eqKindLinear
      : meta.isComplex
        ? dict.eqKindComplex
        : Math.abs(meta.disc) < 1e-6
          ? dict.eqKindDouble
          : dict.eqKindReal;
  const chips = [...baseChips, kindLabel];
  container.replaceChildren(
    ...chips.map((txt, idx) => {
      const span = document.createElement("span");
      span.className = idx === chips.length - 1 ? "telemetry-chip is-accent" : "telemetry-chip";
      span.textContent = txt;
      return span;
    })
  );
}

function syncDynamicEquationContext(eqText, mode = "custom") {
  const typedRaw = String(eqText || "").trim();
  const raw = typedRaw || SCENE_EQ_RAW.aarav;
  state.activeEquation = raw;
  const meta = parseEquationMeta(raw);
  const invalidCustom = mode === "custom" && Boolean(typedRaw) && !meta.valid;

  const shouldConcealRoots =
    Boolean(state.view) && state.view.phase !== "understood" && state.view.phase !== "not_yet";

  if (!invalidCustom) {
    ambientField.setEquation(raw, { revealRoots: !shouldConcealRoots });
  } else if (shouldConcealRoots) {
    ambientField.setEquation(SCENE_EQ_RAW.aarav, { revealRoots: false });
  }

  if (!state.view) {
    if (!invalidCustom) {
      heroScene.setRevealRoots(true);
      heroScene.setEquation(raw, mode);
    }
    renderTelemetryChips(el.stage3dTelemetry, meta, {
      revealRoots: true,
      invalidCustom,
      inSession: false,
    });
  } else if (state.session3dOpen) {
    sessionScene.setRevealRoots(!shouldConcealRoots);
    if (invalidCustom) {
      sessionScene.setUnsupported(raw);
    } else {
      const sessionMode =
        state.sampleName && state.view.phase !== "prove" && raw === SCENE_EQ_RAW[state.sampleName]
          ? state.sampleName
          : "custom";
      sessionScene.setEquation(raw, sessionMode);
    }
    setText(el.session3dEq, formatPrettyMath(raw));
    renderTelemetryChips(el.session3dChips, meta, {
      revealRoots: !shouldConcealRoots,
      invalidCustom,
      inSession: true,
    });
  }

  // Morph background drafting SVG parabola dynamically (uniform M..Q command so CSS d-transition interpolates smoothly)
  if (el.bgArcParabola && !invalidCustom) {
    let pathD;
    if (meta.degree === 1) {
      const tilt = meta.b >= 0 ? 190 : -190;
      pathD = `M -360 ${tilt} Q 0 0 360 ${-tilt}`;
    } else {
      const cx = Math.max(-140, Math.min(140, Math.round((meta.vertexX || 0) * 14)));
      const depth = Math.max(170, Math.min(310, Math.round(230 + Math.min(3, Math.abs(meta.a)) * 22)));
      pathD =
        meta.a < 0
          ? `M -360 240 Q ${cx} ${-depth} 360 240`
          : `M -360 -240 Q ${cx} ${depth} 360 -240`;
    }
    el.bgArcParabola.setAttribute("d", pathD);
  }

  // Update background floating math formulas & 3D prism/gyro labels dynamically (never leak roots in active coaching)
  if (!invalidCustom) {
    if (meta.degree === 1) {
      setText(
        el.bgFormulaTl,
        shouldConcealRoots ? "deg = 1" : `${meta.variable} = ${formatShortNum(meta.roots[0])}`
      );
      setText(el.bgFormulaTr, shouldConcealRoots ? "Linear" : "deg = 1");
      const cVal = Math.abs(meta.c) < 1e-6 ? 0 : meta.c;
      const cPart =
        cVal === 0
          ? ""
          : cVal > 0
            ? ` + ${formatShortNum(cVal)}`
            : ` − ${formatShortNum(Math.abs(cVal))}`;
      setText(el.bgFormulaBl, `y = ${formatShortNum(meta.b)}${meta.variable}${cPart}`);
      setText(el.bgFormulaBr, `slope = ${formatShortNum(meta.b)}`);
      setText(el.bgPrismFront, meta.variable);
      setText(el.bgPrismRight, "deg1");
      setText(el.bgPrismTop, "=");
      setText(el.bgGyroCore, meta.variable);
    } else {
      const sumRoots = -meta.b / meta.a;
      const prodRoots = meta.c / meta.a;
      setText(el.bgFormulaTl, `Δ = ${formatShortNum(meta.disc)}`);
      setText(
        el.bgFormulaTr,
        shouldConcealRoots ? "deg = 2" : `α + β = ${formatShortNum(sumRoots)}`
      );
      setText(
        el.bgFormulaBl,
        shouldConcealRoots
          ? `a = ${formatShortNum(meta.a)}`
          : `V(${formatShortNum(meta.vertexX)}, ${formatShortNum(meta.vertexY)})`
      );
      setText(
        el.bgFormulaBr,
        shouldConcealRoots
          ? meta.isComplex
            ? "ℂ roots"
            : Math.abs(meta.disc) < 1e-6
              ? "1 root"
              : "2 real roots"
          : `α·β = ${formatShortNum(prodRoots)}`
      );
      setText(el.bgPrismFront, `${meta.variable}²`);
      setText(el.bgPrismRight, "Δ");
      setText(el.bgPrismTop, meta.isComplex ? "ℂ" : "±");
      setText(el.bgGyroCore, meta.isComplex ? "ℂ" : "Δ");
    }
  }

  if (el.sheetLineMark && state.selectedPhotos.length === 0) {
    const pretty = formatPrettyMath(raw);
    const shortMark = pretty.length > 14 ? pretty.slice(0, 12) + "…" : pretty;
    setText(el.sheetLineMark, shortMark || "x² − 3x");
  }
}

function applyTheme(theme, emitPulse = false) {
  const next = VALID_THEMES.has(theme) ? theme : "parchment";
  state.theme = next;
  document.documentElement.dataset.theme = next;
  for (const btn of el.themeDots) {
    const active = btn.dataset.themeChoice === next;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-checked", String(active));
  }
  heroScene.refreshTheme();
  sessionScene.refreshTheme();
  ambientField.refreshTheme();
  if (emitPulse) {
    ambientField.triggerPulse(1.0);
  }
  persistPrefs();
}

function applyFxPreference(enabled) {
  const reduced = prefersReducedMotion();
  const effective = Boolean(enabled) && !reduced;
  state.fxEnabled = Boolean(enabled);
  document.documentElement.dataset.fx = effective ? "on" : "off";
  if (el.btnFxToggle) {
    el.btnFxToggle.setAttribute("aria-pressed", String(effective));
    el.btnFxToggle.disabled = reduced;
  }
  ambientField.setEnabled(effective);
  heroScene.setEnabled(effective && !state.view);
  sessionScene.setEnabled(effective && Boolean(state.view) && state.session3dOpen);
  persistPrefs();
}

function setSceneMode(mode) {
  if (!SCENE_EQ_LABELS[mode]) return;
  state.sceneMode = mode;
  setText(el.stage3dEq, SCENE_EQ_LABELS[mode]);
  for (const pill of el.modePills) {
    pill.classList.toggle("is-active", pill.dataset.sceneMode === mode);
  }
  if (el.stageEqInput && document.activeElement !== el.stageEqInput) {
    el.stageEqInput.value = "";
  }
  syncDynamicEquationContext(SCENE_EQ_RAW[mode] || SCENE_EQ_LABELS[mode], mode);
}

function persistPrefs() {
  savePreferences({
    theme: state.theme,
    fx: state.fxEnabled,
    language: state.language,
    bgStyle: state.bgStyle,
    timeMood: state.timeMood,
    bgIntensity: state.bgIntensity,
  });
}

function clearError() {
  el.errorBanner.hidden = true;
  el.btnErrorFallback.hidden = true;
  setText(el.errorText, "");
}

function showError(message, showTypeFallback = false) {
  const dict = t();
  setText(el.errorTitle, dict.errTitle);
  setText(el.errorText, message);
  el.btnErrorFallback.hidden = !showTypeFallback;
  el.errorBanner.hidden = false;
  el.errorBanner.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function setBusy(isBusy, labelText = "") {
  state.busy = isBusy;
  const dict = t();
  el.loadingStatus.hidden = !isBusy;
  setText(el.loadingText, labelText || dict.sending);

  const controls = [
    el.btnReadPhotos,
    el.btnTypeInstead,
    el.btnConfirmSubmit,
    el.btnTurnSubmit,
    el.btnIdk,
    el.btnTellMe,
    el.btnAddLine,
    el.photoInput,
    ...el.sampleBtns,
  ];
  for (const ctrl of controls) {
    if (ctrl) {
      ctrl.disabled = isBusy;
    }
  }
}

function revokePhotoUrls(list) {
  for (const item of list) {
    if (item && item.previewUrl) {
      URL.revokeObjectURL(item.previewUrl);
    }
  }
}

function isHeicFile(file) {
  const name = (file.name || "").toLowerCase();
  const type = (file.type || "").toLowerCase();
  return (
    type === "image/heic" ||
    type === "image/heif" ||
    name.endsWith(".heic") ||
    name.endsWith(".heif")
  );
}

function loadImageFallback(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("decode_failed"));
    };
    img.src = url;
  });
}

async function preparePhotoForUpload(file) {
  if (isHeicFile(file)) {
    return {
      blob: file,
      name: file.name || "photo.heic",
      previewUrl: null,
    };
  }

  let bitmap = null;
  let imgEl = null;
  let width = 0;
  let height = 0;

  try {
    if (typeof createImageBitmap === "function") {
      bitmap = await createImageBitmap(file);
      width = bitmap.width;
      height = bitmap.height;
    } else {
      imgEl = await loadImageFallback(file);
      width = imgEl.naturalWidth || imgEl.width;
      height = imgEl.naturalHeight || imgEl.height;
    }

    if (width <= 0 || height <= 0) {
      throw new Error("empty_image");
    }

    const longSide = Math.max(width, height);
    const scale = longSide > MAX_IMAGE_DIM ? MAX_IMAGE_DIM / longSide : 1;
    const outW = Math.max(1, Math.round(width * scale));
    const outH = Math.max(1, Math.round(height * scale));

    const canvas = document.createElement("canvas");
    canvas.width = outW;
    canvas.height = outH;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      throw new Error("no_canvas");
    }

    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, outW, outH);
    if (bitmap) {
      ctx.drawImage(bitmap, 0, 0, outW, outH);
      bitmap.close();
      bitmap = null;
    } else if (imgEl) {
      ctx.drawImage(imgEl, 0, 0, outW, outH);
    }

    const resizedBlob = await new Promise((resolve) => {
      canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.85);
    });

    if (!resizedBlob) {
      throw new Error("toBlob_failed");
    }

    const baseName = (file.name || "photo").replace(/\.[^.]+$/, "");
    return {
      blob: resizedBlob,
      name: `${baseName}.jpg`,
      previewUrl: URL.createObjectURL(resizedBlob),
    };
  } catch {
    if (bitmap && typeof bitmap.close === "function") {
      bitmap.close();
    }
    const fallbackUrl =
      file.type && file.type.startsWith("image/") ? URL.createObjectURL(file) : null;
    return {
      blob: file,
      name: file.name || "photo",
      previewUrl: fallbackUrl,
    };
  }
}

function renderSelectedPhotos() {
  const dict = t();
  el.selectedPhotos.replaceChildren();
  if (state.selectedPhotos.length === 0) {
    el.selectedPhotos.hidden = true;
    el.btnReadPhotos.hidden = true;
    if (el.sheetLineMark) {
      const pretty = formatPrettyMath(state.activeEquation || SCENE_EQ_RAW.aarav);
      setText(el.sheetLineMark, pretty.length > 14 ? pretty.slice(0, 12) + "…" : pretty);
    }
    return;
  }

  el.selectedPhotos.hidden = false;
  el.btnReadPhotos.hidden = false;
  if (el.sheetLineMark) {
    setText(el.sheetLineMark, dict.photosReady(state.selectedPhotos.length));
  }

  state.selectedPhotos.forEach((item, index) => {
    const card = document.createElement("div");
    card.className = "thumb-item";

    if (item.previewUrl) {
      const img = document.createElement("img");
      img.src = item.previewUrl;
      img.alt = `Selected page ${index + 1}`;
      card.appendChild(img);
    }

    const meta = document.createElement("div");
    meta.className = "thumb-meta";

    const nameSpan = document.createElement("span");
    nameSpan.className = "thumb-name";
    nameSpan.textContent = item.name;

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "thumb-remove";
    removeBtn.setAttribute("aria-label", `Remove ${item.name}`);
    removeBtn.textContent = "×";
    removeBtn.addEventListener("click", () => {
      const removed = state.selectedPhotos.splice(index, 1);
      revokePhotoUrls(removed);
      if (state.selectedPhotos.length === 0) {
        el.photoInput.value = "";
      }
      renderSelectedPhotos();
    });

    meta.append(nameSpan, removeBtn);
    card.appendChild(meta);
    el.selectedPhotos.appendChild(card);
  });
}

function renderPreviewPane() {
  const dict = t();
  el.previewBody.replaceChildren();

  const hasPhotos = state.sessionPreviewUrls.length > 0;
  const hasSample = Boolean(state.sampleName);

  if (!hasPhotos && !hasSample) {
    el.previewPane.hidden = true;
    el.sessionLayout.classList.remove("has-preview");
    return;
  }

  el.previewPane.hidden = false;
  el.sessionLayout.classList.add("has-preview");
  setText(el.previewTitle, dict.previewTitle);
  setText(el.previewBadge, hasPhotos ? dict.previewChipPhoto : dict.previewChipSample);

  if (hasPhotos) {
    state.sessionPreviewUrls.forEach((url, idx) => {
      const img = document.createElement("img");
      img.className = "preview-photo";
      img.src = url;
      img.alt = `Uploaded page ${idx + 1}`;
      img.tabIndex = 0;
      img.setAttribute("role", "button");
      img.setAttribute("aria-pressed", "false");
      img.title = dict.zoomInHint;
      const toggleZoom = () => {
        const zoomed = img.classList.toggle("is-zoomed");
        img.setAttribute("aria-pressed", String(zoomed));
        img.title = zoomed ? dict.zoomOutHint : dict.zoomInHint;
      };
      img.addEventListener("click", toggleZoom);
      img.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          toggleZoom();
        }
      });
      el.previewBody.appendChild(img);
    });
  } else if (hasSample) {
    const box = document.createElement("div");
    box.className = "sample-preview-card";
    const title = document.createElement("strong");
    title.textContent = dict.previewSampleTitle;
    const desc = document.createElement("span");
    const info = SAMPLE_INFO[state.sampleName];
    desc.textContent = info ? info[state.language] || info.en : state.sampleName;
    box.append(title, desc);

    const snapLines =
      state.sampleSnapshotLines.length > 0
        ? state.sampleSnapshotLines
        : Array.isArray(state.view?.lines)
          ? state.view.lines
          : [];
    if (snapLines.length > 0) {
      const miniList = document.createElement("ol");
      miniList.className = "sample-mini-lines";
      const marks = state.view?.phase === "suspect" || state.view?.phase === "fix" ? state.view?.marks || {} : {};
      snapLines.forEach((lineText, idx) => {
        const li = document.createElement("li");
        const mark = marks[String(idx)] || "";
        li.className = mark ? `sample-mini-line is-${mark}` : "sample-mini-line";
        const idxSpan = document.createElement("span");
        idxSpan.className = "sample-mini-idx";
        idxSpan.textContent = String(idx + 1);
        const txtSpan = document.createElement("span");
        txtSpan.className = "sample-mini-txt";
        txtSpan.textContent = formatPrettyMath(lineText) || lineText;
        li.append(idxSpan, txtSpan);
        miniList.appendChild(li);
      });
      box.appendChild(miniList);
    }
    el.previewBody.appendChild(box);
  }
}

function buildHighlightedPreview(lineText, unsureTokens) {
  const container = document.createElement("span");
  container.className = "unsure-preview";

  const tokens = Array.from(new Set(unsureTokens.filter((tok) => tok && tok.length > 0)));
  if (tokens.length === 0) {
    container.textContent = lineText;
    return container;
  }

  let cursor = 0;
  while (cursor < lineText.length) {
    let matchedToken = "";
    for (const tok of tokens) {
      if (lineText.startsWith(tok, cursor) && tok.length > matchedToken.length) {
        matchedToken = tok;
      }
    }
    if (matchedToken) {
      const mark = document.createElement("span");
      mark.className = "unsure-char";
      mark.textContent = matchedToken;
      container.appendChild(mark);
      cursor += matchedToken.length;
    } else {
      let nextMatch = lineText.length;
      for (const tok of tokens) {
        const pos = lineText.indexOf(tok, cursor);
        if (pos !== -1 && pos < nextMatch) {
          nextMatch = pos;
        }
      }
      container.appendChild(document.createTextNode(lineText.slice(cursor, nextMatch)));
      cursor = nextMatch;
    }
  }
  return container;
}

function renderConfirmLines() {
  const dict = t();
  el.confirmLinesList.replaceChildren();
  let anyUnsure = false;

  state.confirmDraftItems.forEach((item, idx) => {
    const tokens = Array.isArray(item.unsureTokens) ? item.unsureTokens : [];
    if (tokens.length > 0) {
      anyUnsure = true;
    }

    const li = document.createElement("li");
    li.className = tokens.length > 0 ? "confirm-line-item has-unsure" : "confirm-line-item";

    const row = document.createElement("div");
    row.className = "confirm-line-row";

    const num = document.createElement("span");
    num.className = "line-num";
    num.textContent = String(idx + 1);

    const input = document.createElement("input");
    input.type = "text";
    input.className = "math-input";
    input.maxLength = 120;
    input.autocomplete = "off";
    input.autocapitalize = "off";
    input.spellcheck = false;
    input.value = item.text;
    input.setAttribute("aria-label", `Line ${idx + 1}`);

    let previewHost = null;
    const prettyLinePill = document.createElement("div");
    prettyLinePill.className = "math-pretty-pill confirm-line-pretty";
    prettyLinePill.setAttribute("aria-hidden", "true");
    updatePrettyPreview(item.text, prettyLinePill);

    input.addEventListener("input", (event) => {
      item.text = event.target.value;
      updatePrettyPreview(item.text, prettyLinePill);
      if (previewHost && tokens.length > 0) {
        previewHost.replaceWith(buildHighlightedPreview(item.text, tokens));
        previewHost = li.querySelector(".unsure-preview");
      }
    });

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "btn-remove-line";
    removeBtn.setAttribute("aria-label", `Remove line ${idx + 1}`);
    removeBtn.textContent = "×";
    removeBtn.addEventListener("click", () => {
      state.confirmDraftItems.splice(idx, 1);
      renderConfirmLines();
    });

    row.append(num, input, removeBtn);
    li.appendChild(row);
    li.appendChild(prettyLinePill);

    if (tokens.length > 0) {
      const unsureRow = document.createElement("div");
      unsureRow.className = "unsure-row";

      const badge = document.createElement("span");
      badge.className = "unsure-badge";
      badge.textContent = `${dict.unsureTag} ${tokens.join(" ")}`;

      previewHost = buildHighlightedPreview(item.text, tokens);
      unsureRow.append(badge, previewHost);
      li.appendChild(unsureRow);
    }

    el.confirmLinesList.appendChild(li);
  });

  if (el.confirmLinesCount) {
    setText(el.confirmLinesCount, dict.linesCount(state.confirmDraftItems.length, MAX_LINES));
  }
  el.confirmUnsureHint.hidden = !anyUnsure;
  el.btnAddLine.disabled = state.confirmDraftItems.length >= MAX_LINES || state.busy;
}

function createSvgElement(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, val] of Object.entries(attrs)) {
    node.setAttribute(key, String(val));
  }
  return node;
}

function applyVisualPerspective(mode) {
  state.visualMode = mode === "3d" ? "3d" : "2d";
  const is3d = state.visualMode === "3d";
  el.btnVisual2d.classList.toggle("is-active", !is3d);
  el.btnVisual2d.setAttribute("aria-pressed", String(!is3d));
  el.btnVisual3d.classList.toggle("is-active", is3d);
  el.btnVisual3d.setAttribute("aria-pressed", String(is3d));
  el.visualSvgHost.hidden = is3d;
  el.visualSvgHost.setAttribute("aria-hidden", String(is3d));
  el.visual3dStage.hidden = !is3d;
  el.visual3dStage.setAttribute("aria-hidden", String(!is3d));
}

function renderAreaTilesVisual(visual) {
  const dict = t();
  el.visualSvgHost.replaceChildren();
  el.visual3dStage.replaceChildren();

  if (!visual || visual.kind !== "area_tiles") {
    el.visualContainer.hidden = true;
    return;
  }

  el.visualContainer.hidden = false;
  const v = visual.var || "x";
  const a = Number(visual.a) || 0;
  const absA = Math.abs(a);
  const signA = a >= 0 ? `+ ${absA}` : `- ${absA}`;
  const captionText = dict.visualCaption(v, a);
  setText(el.visualCaption, captionText);
  el.visual3dStage.setAttribute("aria-label", captionText);

  // Accessible theme-aware 2D SVG
  const svg = createSvgElement("svg", {
    viewBox: "0 0 280 250",
    role: "img",
    "aria-label": captionText,
  });

  const x0 = 56;
  const y0 = 36;
  const w1 = 118;
  const w2 = 72;

  const topLeftLbl = createSvgElement("text", {
    x: x0 + w1 / 2,
    y: 24,
    "text-anchor": "middle",
    class: "area-svg-dim",
    "font-size": "14",
    "font-weight": "700",
    "font-family": "ui-monospace, Consolas, monospace",
  });
  topLeftLbl.textContent = v;

  const topRightLbl = createSvgElement("text", {
    x: x0 + w1 + w2 / 2,
    y: 24,
    "text-anchor": "middle",
    class: "area-svg-dim-accent",
    "font-size": "14",
    "font-weight": "700",
    "font-family": "ui-monospace, Consolas, monospace",
  });
  topRightLbl.textContent = signA;

  const leftTopLbl = createSvgElement("text", {
    x: 42,
    y: y0 + w1 / 2 + 5,
    "text-anchor": "end",
    class: "area-svg-dim",
    "font-size": "14",
    "font-weight": "700",
    "font-family": "ui-monospace, Consolas, monospace",
  });
  leftTopLbl.textContent = v;

  const leftBotLbl = createSvgElement("text", {
    x: 42,
    y: y0 + w1 + w2 / 2 + 5,
    "text-anchor": "end",
    class: "area-svg-dim-accent",
    "font-size": "14",
    "font-weight": "700",
    "font-family": "ui-monospace, Consolas, monospace",
  });
  leftBotLbl.textContent = signA;

  svg.append(topLeftLbl, topRightLbl, leftTopLbl, leftBotLbl);

  const tiles = [
    {
      x: x0,
      y: y0,
      w: w1,
      h: w1,
      rectCls: "area-svg-rect-x2 area-svg-tile",
      textCls: "area-svg-text-x2",
      dash: "",
      label: `${v}²`,
      sub: "",
      cls: "is-x2",
      detail: `${v} × ${v} = ${v}²`,
    },
    {
      x: x0 + w1,
      y: y0,
      w: w2,
      h: w1,
      rectCls: "area-svg-rect-missing area-svg-tile",
      textCls: "area-svg-text-missing",
      dash: "5 3",
      label: `${a}·${v}`,
      sub: dict.visualMissing,
      cls: "is-missing",
      detail: `${v} × ${signA} = ${a}·${v} (${dict.visualMissing})`,
    },
    {
      x: x0,
      y: y0 + w1,
      w: w1,
      h: w2,
      rectCls: "area-svg-rect-missing area-svg-tile",
      textCls: "area-svg-text-missing",
      dash: "5 3",
      label: `${a}·${v}`,
      sub: dict.visualMissing,
      cls: "is-missing",
      detail: `${signA} × ${v} = ${a}·${v} (${dict.visualMissing})`,
    },
    {
      x: x0 + w1,
      y: y0 + w1,
      w: w2,
      h: w2,
      rectCls: "area-svg-rect-const area-svg-tile",
      textCls: "area-svg-text-const",
      dash: "",
      label: String(a * a),
      sub: "",
      cls: "is-const",
      detail: `${signA} × ${signA} = ${a * a}`,
    },
  ];

  setText(el.visualTileReadout, dict.visualInspectHint);

  const plateWrap = document.createElement("div");
  plateWrap.className = "tiles-3d-wrap";

  const dimTop = document.createElement("div");
  dimTop.className = "tiles-3d-dim-top";
  const dimTopA = document.createElement("span");
  dimTopA.textContent = v;
  const dimTopB = document.createElement("span");
  dimTopB.className = "is-accent";
  dimTopB.textContent = signA;
  dimTop.append(dimTopA, dimTopB);

  const dimLeft = document.createElement("div");
  dimLeft.className = "tiles-3d-dim-left";
  const dimLeftA = document.createElement("span");
  dimLeftA.textContent = v;
  const dimLeftB = document.createElement("span");
  dimLeftB.className = "is-accent";
  dimLeftB.textContent = signA;
  dimLeft.append(dimLeftA, dimLeftB);

  const plate3d = document.createElement("div");
  plate3d.className = "tiles-3d-plate";

  const svgTileNodes = [];
  const blockTileNodes = [];

  const highlightTile = (tileIdx) => {
    svgTileNodes.forEach((n, i) => n.classList.toggle("is-active-tile", i === tileIdx));
    blockTileNodes.forEach((n, i) => n.classList.toggle("is-active-tile", i === tileIdx));
    setText(el.visualTileReadout, tiles[tileIdx]?.detail || dict.visualInspectHint);
  };

  tiles.forEach((tile, tileIdx) => {
    const rectAttrs = {
      x: tile.x,
      y: tile.y,
      width: tile.w,
      height: tile.h,
      class: tile.rectCls,
      "stroke-width": "2",
      tabindex: "0",
      role: "button",
      "aria-label": tile.detail,
    };
    if (tile.dash) {
      rectAttrs["stroke-dasharray"] = tile.dash;
    }
    const rect = createSvgElement("rect", rectAttrs);
    rect.addEventListener("pointerenter", () => highlightTile(tileIdx));
    rect.addEventListener("focus", () => highlightTile(tileIdx));
    rect.addEventListener("click", () => highlightTile(tileIdx));
    rect.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        highlightTile(tileIdx);
      }
    });
    svgTileNodes.push(rect);
    svg.appendChild(rect);

    const text = createSvgElement("text", {
      x: tile.x + tile.w / 2,
      y: tile.y + tile.h / 2 + (tile.sub ? -2 : 5),
      "text-anchor": "middle",
      class: tile.textCls,
      "font-size": "15",
      "font-weight": "700",
      "font-family": "ui-monospace, Consolas, monospace",
    });
    text.textContent = tile.label;
    svg.appendChild(text);

    if (tile.sub) {
      const subText = createSvgElement("text", {
        x: tile.x + tile.w / 2,
        y: tile.y + tile.h / 2 + 15,
        "text-anchor": "middle",
        class: tile.textCls,
        "font-size": "11",
        "font-weight": "600",
        "font-family": "system-ui, sans-serif",
      });
      subText.textContent = tile.sub;
      svg.appendChild(subText);
    }

    const block = document.createElement("div");
    block.className = `tile-3d ${tile.cls}`;
    block.setAttribute("tabindex", "0");
    block.setAttribute("role", "button");
    block.setAttribute("aria-label", tile.detail);
    const mainSpan = document.createElement("span");
    mainSpan.textContent = tile.label;
    block.appendChild(mainSpan);
    if (tile.sub) {
      const subSpan = document.createElement("span");
      subSpan.className = "tile-3d-sub";
      subSpan.textContent = tile.sub;
      block.appendChild(subSpan);
    }
    block.addEventListener("pointerenter", () => highlightTile(tileIdx));
    block.addEventListener("focus", () => highlightTile(tileIdx));
    block.addEventListener("click", () => highlightTile(tileIdx));
    block.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        highlightTile(tileIdx);
      }
    });
    blockTileNodes.push(block);
    plate3d.appendChild(block);
  });

  el.visualSvgHost.appendChild(svg);
  plateWrap.append(dimTop, dimLeft, plate3d);
  el.visual3dStage.appendChild(plateWrap);
  applyVisualPerspective(state.visualMode);
}

function renderWorkingLines(view) {
  const dict = t();
  el.workingLinesList.replaceChildren();
  const isTapMode = view.input === "tap";
  const marks = view.marks || {};
  const prevLines = state.renderedLinesSession === view.session_id ? state.renderedLines : [];
  state.renderedLines = [...view.lines];
  state.renderedLinesSession = view.session_id;

  if (view.lines.length === 0) {
    const emptyLi = document.createElement("li");
    emptyLi.className = "field-hint";
    emptyLi.textContent = dict.emptyProveHint;
    el.workingLinesList.appendChild(emptyLi);
    return;
  }

  view.lines.forEach((lineText, idx) => {
    const li = document.createElement("li");
    const isLatest = !isTapMode && idx === view.lines.length - 1 && (view.phase === "fix" || view.phase === "prove");
    const isEntering = idx >= prevLines.length || prevLines[idx] !== lineText;
    li.className = "working-line-item";
    if (isLatest) li.classList.add("is-latest");
    if (isEntering) li.classList.add("is-entering");

    const num = document.createElement("span");
    num.className = "line-num";
    num.textContent = String(idx + 1);

    const mark = marks[String(idx)] || "";
    const box = document.createElement(isTapMode ? "button" : "div");
    box.className = "working-line-box";
    if (mark) {
      box.classList.add(`is-${mark}`);
    }

    if (isTapMode) {
      box.type = "button";
      box.dataset.lineIndex = String(idx);
      box.setAttribute("aria-label", `Line ${idx + 1}: ${lineText}`);
      box.addEventListener("click", () => {
        void sendTurn("tap", String(idx));
      });
    }

    const lineBody = document.createElement("div");
    lineBody.className = "working-line-body";

    const textSpan = document.createElement("span");
    textSpan.className = "working-line-text";
    textSpan.textContent = lineText;
    lineBody.appendChild(textSpan);

    const pretty = formatPrettyMath(lineText);
    if (pretty && pretty !== lineText) {
      const prettySub = document.createElement("span");
      prettySub.className = "working-line-pretty";
      prettySub.setAttribute("aria-hidden", "true");
      prettySub.textContent = pretty;
      lineBody.appendChild(prettySub);
    }
    box.appendChild(lineBody);

    if (mark && dict.marks[mark]) {
      const badge = document.createElement("span");
      badge.className = `mark-badge mark-${mark}`;
      badge.textContent = dict.marks[mark];
      box.appendChild(badge);
    }

    li.append(num, box);
    el.workingLinesList.appendChild(li);
  });
}

function updateStepper(phase) {
  const order = ["confirm", "suspect", "fix", "prove"];
  const currentIdx =
    phase === "understood" || phase === "not_yet" ? 4 : Math.max(0, order.indexOf(phase));

  el.stepperItems.forEach((item, idx) => {
    const isDone = idx < currentIdx;
    const isActive = idx === currentIdx;
    item.classList.toggle("is-done", isDone);
    item.classList.toggle("is-active", isActive);
    if (isActive) {
      item.setAttribute("aria-current", "step");
    } else {
      item.removeAttribute("aria-current");
    }
  });
}

function applyTranslations() {
  const dict = t();
  document.documentElement.lang = state.language === "hinglish" ? "en-IN" : "en";

  el.langEn.classList.toggle("is-active", state.language === "en");
  el.langEn.setAttribute("aria-pressed", String(state.language === "en"));
  el.langHinglish.classList.toggle("is-active", state.language === "hinglish");
  el.langHinglish.setAttribute("aria-pressed", String(state.language === "hinglish"));

  applyBackdropPersonalization(false);
  setText(el.scopePill, dict.scopePill);
  setText(el.brandSubtitle, dict.brandSubtitle);
  setText(el.btnResetTop, dict.newQuestion);
  setText(el.fxLabel, dict.fxLabel);

  setText(el.startEyebrow, dict.startEyebrow);
  setText(el.startHeading, dict.startHeading);
  setText(el.startLead, dict.startLead);
  setBoldLeadText(el.disclosureText, dict.disclosurePrefix, dict.disclosureBody);
  setText(el.privacyText, dict.privacyNote);

  setText(el.photoLabel, dict.addPhotos);
  setText(el.photoHint, dict.photoHint);
  setText(el.btnReadPhotos, dict.readPhotos);
  setText(el.btnTypeInstead, dict.typeInstead);

  setText(el.stage3dKicker, dict.stage3dKicker);
  setText(el.stage3dHint, dict.dragHint);
  setText(el.modePillAarav, dict.modeAarav);
  setText(el.modePillMeena, dict.modeMeena);
  setText(el.modePillCorrect, dict.modeCorrect);
  if (el.stageEqInput) {
    el.stageEqInput.placeholder = dict.stageEqPlaceholder;
  }
  setText(el.btnStageCheck, dict.stageCheckBtn);
  if (el.btnHeroSpin) {
    el.btnHeroSpin.setAttribute("aria-label", state.heroAutoSpin ? dict.spinPause : dict.spinPlay);
  }

  setText(el.samplesLabel, dict.samplesLabel);

  const aaravSpans = el.sampleAarav.querySelectorAll("span");
  setText(aaravSpans[0], dict.sampleAaravName);
  setText(aaravSpans[1], dict.sampleAaravDesc);

  const meenaSpans = el.sampleMeena.querySelectorAll("span");
  setText(meenaSpans[0], dict.sampleMeenaName);
  setText(meenaSpans[1], dict.sampleMeenaDesc);

  const correctSpans = el.sampleCorrect.querySelectorAll("span");
  setText(correctSpans[0], dict.sampleCorrectName);
  setText(correctSpans[1], dict.sampleCorrectDesc);

  setText(el.stepLblConfirm, dict.stepper.confirm);
  setText(el.stepLblSuspect, dict.stepper.suspect);
  setText(el.stepLblFix, dict.stepper.fix);
  setText(el.stepLblProve, dict.stepper.prove);

  setText(el.confirmQuestionLabel, dict.confirmQuestionLabel);
  setText(el.confirmLinesLabel, dict.confirmLinesLabel);
  setText(el.btnAddLine, dict.addLine);
  setText(el.confirmUnsureHint, dict.unsureLegend);
  setText(el.btnConfirmSubmit, dict.confirmSubmit);

  setText(el.questionTag, dict.questionTag);
  setText(
    el.btnToggleSession3d,
    state.session3dOpen ? dict.toggleSession3dHide : dict.toggleSession3dShow
  );
  setText(el.session3dHint, dict.dragHint);
  if (el.btnSession3dSpin) {
    el.btnSession3dSpin.setAttribute("aria-label", state.session3dAutoSpin ? dict.spinPause : dict.spinPlay);
  }
  setText(el.btnTurnSubmit, dict.sendBtn);
  setText(el.btnIdk, dict.idkBtn);
  setText(el.btnTellMe, dict.tellMeBtn);

  setText(el.endCardHeading, dict.endTitle);
  setText(el.lblCanDo, dict.lblCanDo);
  setText(el.lblNotYet, dict.lblNotYet);
  setText(el.lblAskTeacher, dict.lblAskTeacher);
  setText(el.lblTryNext, dict.lblTryNext);
  setText(el.btnDownloadCard, dict.downloadCard);
  setText(el.btnStartAnother, dict.startAnother);

  setText(el.btnErrorFallback, dict.typeInstead);
  setText(el.btnErrorDismiss, dict.errDismiss);
  setText(el.footerPrivacy, dict.footerPrivacy);
  setHelplineFooter(el.footerHelpline, dict.footerHelplineLead, "14416", dict.footerHelplineTail);

  if (state.view) {
    if (state.view.phase === "confirm" && dict.confirmPrompt) {
      state.view.message = dict.confirmPrompt;
    }
    renderView(state.view, false);
  }
}

function renderView(view, resetDraft = true) {
  const prevPhase = state.lastPhase;
  state.view = view;
  const dict = t();

  if (!view) {
    state.lastPhase = null;
    state.session3dOpen = false;
    document.documentElement.dataset.phase = "start";
    ambientField.setPhase("start");
    el.screenStart.hidden = false;
    el.screenSession.hidden = true;
    el.btnResetTop.hidden = true;
    if (el.session3dDrawer) {
      el.session3dDrawer.hidden = true;
    }
    if (el.btnToggleSession3d) {
      el.btnToggleSession3d.setAttribute("aria-expanded", "false");
    }
    sessionScene.setEnabled(false);
    heroScene.setEnabled(state.fxEnabled && !prefersReducedMotion());
    heroScene.resize();
    syncDynamicEquationContext(
      el.stageEqInput?.value.trim() || SCENE_EQ_RAW[state.sceneMode] || SCENE_EQ_RAW.aarav,
      el.stageEqInput?.value.trim() ? "custom" : state.sceneMode
    );
    return;
  }

  state.lastPhase = view.phase;
  document.documentElement.dataset.phase = view.phase;
  ambientField.setPhase(view.phase);
  if (prevPhase !== view.phase) {
    ambientField.triggerPulse(0.85);
  }
  heroScene.setEnabled(false);
  el.screenStart.hidden = true;
  el.screenSession.hidden = false;
  el.btnResetTop.hidden = false;

  updateStepper(view.phase);

  setText(el.phaseBadge, dict.phases[view.phase] || view.phase);
  const nextMessage = view.message || "";
  if (el.tutorBanner) {
    const marks = Object.values(view.marks || {});
    const tone =
      view.phase === "understood" || view.phase === "prove"
        ? "prove"
        : marks.includes("broke")
          ? "broke"
          : marks.includes("holds")
            ? "holds"
            : view.phase === "not_yet"
              ? "warning"
              : "neutral";
    el.tutorBanner.dataset.tone = tone;
    if (nextMessage !== state.lastTutorMessage) {
      el.tutorBanner.classList.remove("is-updating");
      void el.tutorBanner.offsetWidth;
      el.tutorBanner.classList.add("is-updating");
    }
  }
  state.lastTutorMessage = nextMessage;
  setText(el.tutorMessage, nextMessage);

  el.confirmForm.hidden = true;
  el.coachingCard.hidden = true;
  el.endCardPanel.hidden = true;

  if (view.input === "confirm" || view.phase === "confirm") {
    el.confirmForm.hidden = false;
    if (resetDraft) {
      const unsureMap = view.unsure || {};
      const prefillQ = state.pendingPrefillQuestion || "";
      state.pendingPrefillQuestion = "";
      const lines = Array.isArray(view.lines) && view.lines.length > 0 ? view.lines : [""];
      state.confirmDraftQuestion = view.question || prefillQ;
      state.sampleSnapshotLines = state.sampleName && Array.isArray(view.lines) ? [...view.lines] : [];
      state.confirmDraftItems = lines.map((lineText, idx) => ({
        text: lineText,
        unsureTokens: Array.isArray(unsureMap[String(idx)]) ? [...unsureMap[String(idx)]] : [],
      }));
      el.confirmQuestion.value = state.confirmDraftQuestion;
    }
    renderPreviewPane();
    updatePrettyPreview(el.confirmQuestion.value, el.confirmQuestionPretty);
    syncDynamicEquationContext(el.confirmQuestion.value || SCENE_EQ_RAW.aarav, "custom");
    renderConfirmLines();
    return;
  }

  renderPreviewPane();

  if (view.phase === "understood" || view.phase === "not_yet" || view.input === "none") {
    sessionScene.setEnabled(false);
    el.endCardPanel.hidden = false;
    const isUnderstood = view.phase === "understood";
    el.endCardPanel.classList.toggle("is-understood", isUnderstood);
    el.endStatusPill.className = isUnderstood
      ? "status-pill is-understood"
      : "status-pill is-not-yet";
    setText(el.endStatusPill, isUnderstood ? dict.statusUnderstood : dict.statusNotYet);

    if (el.endCardMeta) {
      const qPretty = view.card ? formatPrettyMath(view.question || state.activeEquation || "") : "";
      if (qPretty) {
        el.endCardMeta.hidden = false;
        setText(el.endCardMeta, qPretty);
      } else {
        el.endCardMeta.hidden = true;
      }
    }

    if (view.card) {
      el.mistakeCardFields.hidden = false;
      el.btnDownloadCard.hidden = false;
      el.safetyPauseBox.hidden = true;
      setText(el.valCanDo, view.card.can_do || "");
      setText(el.valNotYet, view.card.not_yet || "");
      setText(el.valAskTeacher, view.card.ask_teacher || "");
      setText(el.valTryNext, view.card.try_next || "");
      if (isUnderstood && prevPhase !== "understood" && state.fxEnabled) {
        triggerMasteryBurst(el.celebrationCanvas);
      }
    } else {
      el.mistakeCardFields.hidden = true;
      el.btnDownloadCard.hidden = true;
      el.safetyPauseBox.hidden = false;
      setText(el.safetyPauseText, view.message || "");

      const helplineLead = document.createTextNode(dict.safetyHelplinePrefix);
      const n1 = document.createElement("strong");
      n1.textContent = "14416";
      const mid = document.createTextNode(dict.safetyHelplineMid);
      const n2 = document.createElement("strong");
      n2.textContent = "1800-891-4416";
      el.safetyHelplineDetail.replaceChildren(helplineLead, n1, mid, n2);
    }
    return;
  }

  // Coaching screens: suspect / fix / prove
  el.coachingCard.hidden = false;
  setText(el.displayQuestion, view.question || "");
  updatePrettyPreview(view.question || "", el.displayQuestionPretty);
  syncDynamicEquationContext(view.question || state.activeEquation, "custom");

  if (el.sessionStatsPill) {
    const lineCount = Array.isArray(view.lines) ? view.lines.length : 0;
    const markValues = Object.values(view.marks || {});
    const holdsCount = markValues.filter((m) => m === "holds").length;
    const brokeCount = markValues.filter((m) => m === "broke").length;
    const parts = [dict.statsLines(lineCount)];
    if (holdsCount > 0) parts.push(dict.statsHolds(holdsCount));
    if (brokeCount > 0) parts.push(dict.statsBroke(brokeCount));
    el.sessionStatsPill.hidden = false;
    setText(el.sessionStatsPill, parts.join(" · "));
  }

  if (el.session3dDrawer && el.btnToggleSession3d) {
    el.session3dDrawer.hidden = !state.session3dOpen;
    el.btnToggleSession3d.setAttribute("aria-expanded", String(state.session3dOpen));
    setText(
      el.btnToggleSession3d,
      state.session3dOpen ? dict.toggleSession3dHide : dict.toggleSession3dShow
    );
    if (state.session3dOpen) {
      sessionScene.setEnabled(state.fxEnabled && !prefersReducedMotion());
      sessionScene.resize();
    } else {
      sessionScene.setEnabled(false);
    }
  }

  if (view.input === "tap") {
    setText(el.linesInstruction, dict.instructionTap);
  } else if (view.phase === "prove") {
    setText(el.linesInstruction, dict.instructionProve);
  } else {
    setText(el.linesInstruction, dict.instructionWork);
  }

  renderWorkingLines(view);
  renderAreaTilesVisual(view.visual);

  const showTextInput = view.input === "number" || view.input === "line";
  el.turnForm.hidden = !showTextInput;
  el.helpActions.hidden = false;

  if (showTextInput) {
    if (resetDraft) {
      el.turnInput.value = "";
    }
    updatePrettyPreview(el.turnInput.value, el.turnPrettyPreview);
    if (view.input === "number") {
      setText(el.turnInputLabel, dict.labelNumber);
      el.turnInput.placeholder = dict.placeholderNumber;
      el.turnInput.inputMode = "decimal";
    } else {
      setText(el.turnInputLabel, dict.labelLine);
      el.turnInput.placeholder = dict.placeholderLine;
      el.turnInput.inputMode = "text";
    }
  }
}

async function parseApiError(response, context) {
  const dict = t();
  let serverDetail = "";
  try {
    const data = await response.json();
    if (data && typeof data.detail === "string") {
      serverDetail = data.detail;
    } else if (data && typeof data.error === "string") {
      serverDetail = data.error;
    }
  } catch {
    // Ignore non-JSON error body
  }

  if (response.status === 413) {
    return { message: serverDetail || dict.err413, offerType: context === "start" };
  }
  if (response.status === 415) {
    return { message: serverDetail || dict.err415, offerType: context === "start" };
  }
  if (response.status === 429) {
    return { message: serverDetail || dict.err429, offerType: false };
  }
  if (response.status === 502) {
    return { message: serverDetail || dict.err502, offerType: context === "start" };
  }
  if (response.status === 404) {
    return { message: serverDetail || dict.err404, offerType: false };
  }
  if (response.status === 422 && context === "start") {
    return { message: serverDetail || dict.err422Read, offerType: true };
  }
  return {
    message: serverDetail || `Error ${response.status}`,
    offerType: false,
  };
}

async function startSession({ photos = [], sample = "" } = {}) {
  if (state.busy) {
    return;
  }
  const dict = t();
  clearError();
  setBusy(true, photos.length > 0 ? dict.readingPhoto : dict.sending);

  try {
    const formData = new FormData();
    formData.append("language", state.language);
    if (sample) {
      formData.append("sample", sample);
    }
    for (const item of photos) {
      formData.append("photos", item.blob, item.name);
    }

    const response = await fetch("/session", {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      const err = await parseApiError(response, "start");
      showError(err.message, err.offerType);
      return;
    }

    const view = await response.json();
    revokePhotoUrls(state.sessionPreviewUrls.map((u) => ({ previewUrl: u })));
    if (photos.length > 0) {
      state.sessionPreviewUrls = photos
        .map((p) => p.previewUrl)
        .filter((u) => typeof u === "string" && u.length > 0);
      state.selectedPhotos = state.selectedPhotos.map((p) => ({ ...p, previewUrl: null }));
    } else {
      state.sessionPreviewUrls = [];
      revokePhotoUrls(state.selectedPhotos);
    }
    state.selectedPhotos = [];
    el.photoInput.value = "";
    renderSelectedPhotos();
    state.sampleName = sample || null;

    if (view.language === "en" || view.language === "hinglish") {
      state.language = view.language;
    }
    applyTranslations();
    renderView(view, true);
  } catch {
    showError(dict.errNetwork, false);
  } finally {
    setBusy(false);
  }
}

async function submitConfirm() {
  if (state.busy || !state.view) {
    return;
  }
  const dict = t();
  clearError();

  const question = el.confirmQuestion.value.trim();
  if (!question) {
    showError(dict.errNeedQuestion, false);
    el.confirmQuestion.focus();
    return;
  }

  const lines = state.confirmDraftItems
    .map((item) => item.text.trim())
    .filter((line) => line.length > 0);

  setBusy(true, dict.sending);
  try {
    const response = await fetch(`/session/${encodeURIComponent(state.view.session_id)}/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        lines,
        language: state.language,
      }),
    });

    if (!response.ok) {
      const err = await parseApiError(response, "confirm");
      showError(err.message, false);
      return;
    }

    const view = await response.json();
    if (view.language === "en" || view.language === "hinglish") {
      state.language = view.language;
    }
    applyTranslations();
    renderView(view, true);
  } catch {
    showError(dict.errNetwork, false);
  } finally {
    setBusy(false);
  }
}

async function sendTurn(kind, value) {
  if (state.busy || !state.view) {
    return;
  }
  const dict = t();
  clearError();
  setBusy(true, dict.sending);

  try {
    const response = await fetch(`/session/${encodeURIComponent(state.view.session_id)}/turn`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        kind,
        value,
        language: state.language,
      }),
    });

    if (!response.ok) {
      const err = await parseApiError(response, "turn");
      showError(err.message, false);
      return;
    }

    const view = await response.json();
    if (view.language === "en" || view.language === "hinglish") {
      state.language = view.language;
    }
    applyTranslations();
    renderView(view, true);
  } catch {
    showError(dict.errNetwork, false);
  } finally {
    setBusy(false);
  }
}

function insertAtCursor(text) {
  const input = el.turnInput;
  const start = typeof input.selectionStart === "number" ? input.selectionStart : input.value.length;
  const end = typeof input.selectionEnd === "number" ? input.selectionEnd : input.value.length;
  const before = input.value.slice(0, start);
  const after = input.value.slice(end);
  input.value = `${before}${text}${after}`;
  const nextPos = start + text.length;
  input.setSelectionRange(nextPos, nextPos);
  updatePrettyPreview(input.value, el.turnPrettyPreview);
  input.focus();
}

function backspaceAtCursor() {
  const input = el.turnInput;
  const start = typeof input.selectionStart === "number" ? input.selectionStart : input.value.length;
  const end = typeof input.selectionEnd === "number" ? input.selectionEnd : input.value.length;
  if (start !== end) {
    input.value = input.value.slice(0, start) + input.value.slice(end);
    input.setSelectionRange(start, start);
  } else if (start > 0) {
    input.value = input.value.slice(0, start - 1) + input.value.slice(end);
    input.setSelectionRange(start - 1, start - 1);
  }
  updatePrettyPreview(input.value, el.turnPrettyPreview);
  input.focus();
}

function drawWrappedText(ctx, text, x, y, maxWidth, lineHeight) {
  const words = String(text || "").split(/\s+/);
  let line = "";
  let currentY = y;

  for (const word of words) {
    const testLine = line ? `${line} ${word}` : word;
    if (ctx.measureText(testLine).width > maxWidth && line) {
      ctx.fillText(line, x, currentY);
      line = word;
      currentY += lineHeight;
    } else {
      line = testLine;
    }
  }
  if (line) {
    ctx.fillText(line, x, currentY);
    currentY += lineHeight;
  }
  return currentY;
}

function measureWrappedLines(ctx, text, maxWidth) {
  const words = String(text || "-").split(/\s+/);
  const lines = [];
  let line = "";
  for (const word of words) {
    const testLine = line ? `${line} ${word}` : word;
    if (ctx.measureText(testLine).width > maxWidth && line) {
      lines.push(line);
      line = word;
    } else {
      line = testLine;
    }
  }
  if (line) {
    lines.push(line);
  }
  return lines.length > 0 ? lines : ["-"];
}

function downloadMistakeCardPng() {
  if (!state.view || !state.view.card) {
    return;
  }
  const dict = t();
  const card = state.view.card;
  const rows = [
    [dict.lblCanDo, card.can_do],
    [dict.lblNotYet, card.not_yet],
    [dict.lblAskTeacher, card.ask_teacher],
    [dict.lblTryNext, card.try_next],
  ];

  // Measure dynamic height so long bilingual text never collides with footer
  const probeCanvas = document.createElement("canvas");
  const probeCtx = probeCanvas.getContext("2d");
  let contentHeight = 164;
  if (probeCtx) {
    probeCtx.font = "20px system-ui, sans-serif";
    for (const [, value] of rows) {
      const wrapped = measureWrappedLines(probeCtx, value || "-", 790);
      contentHeight += 28 + wrapped.length * 28 + 22;
    }
  } else {
    contentHeight = 640;
  }

  const canvas = document.createElement("canvas");
  canvas.width = 960;
  canvas.height = Math.max(720, contentHeight + 70);
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    return;
  }

  const isDark = state.theme === "chalkboard";
  const paperBg = isDark ? "#18212A" : state.theme === "blueprint" ? "#F5F9FE" : "#FAF8F4";
  const inkMain = isDark ? "#F2EFE9" : "#171614";
  const inkMuted = isDark ? "#A6B2BF" : "#585348";
  const accent = isDark ? "#34D399" : state.theme === "blueprint" ? "#1D4ED8" : "#1B4D3E";
  const ruleColor = isDark ? "#2B3947" : "#E3DDD0";
  const marginColor = isDark ? "rgba(251, 113, 133, 0.45)" : "rgba(184, 74, 39, 0.35)";

  ctx.fillStyle = paperBg;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.strokeStyle = ruleColor;
  ctx.lineWidth = 1;
  for (let y = 88; y < canvas.height - 48; y += 38) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(canvas.width, y);
    ctx.stroke();
  }

  ctx.strokeStyle = marginColor;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(76, 0);
  ctx.lineTo(76, canvas.height);
  ctx.stroke();

  const drawRoundRect = (x, y, w, h, r) => {
    ctx.beginPath();
    if (typeof ctx.roundRect === "function") {
      ctx.roundRect(x, y, w, h, r);
    } else {
      ctx.rect(x, y, w, h);
    }
    ctx.fill();
  };

  // Corner 1L emblem
  ctx.fillStyle = accent;
  drawRoundRect(852, 30, 52, 52, 12);
  ctx.fillStyle = isDark ? "#07261C" : "#FFFFFF";
  ctx.font = "bold 20px ui-monospace, Consolas, monospace";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("1L", 878, 56);
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";

  ctx.fillStyle = accent;
  ctx.font = "bold 30px Georgia, serif";
  ctx.fillText(`Ek Line — ${dict.endTitle}`, 104, 58);

  const isUnderstood = state.view.phase === "understood";
  const pillLabel = isUnderstood ? dict.statusUnderstood : dict.statusNotYet;
  ctx.font = "bold 16px system-ui, sans-serif";
  const pillWidth = ctx.measureText(pillLabel).width + 28;
  ctx.fillStyle = isUnderstood
    ? isDark
      ? "rgba(22, 101, 52, 0.45)"
      : "#E7F5EC"
    : isDark
      ? "rgba(180, 83, 9, 0.38)"
      : "#FEF3C7";
  drawRoundRect(104, 76, pillWidth, 30, 999);
  ctx.fillStyle = isUnderstood ? (isDark ? "#4ADE80" : "#166534") : isDark ? "#FDE68A" : "#7C3704";
  ctx.fillText(pillLabel, 118, 97);

  let y = 154;
  for (const [label, value] of rows) {
    ctx.fillStyle = inkMuted;
    ctx.font = "bold 14px system-ui, sans-serif";
    ctx.fillText(label.toUpperCase(), 104, y);
    y += 28;

    ctx.fillStyle = inkMain;
    ctx.font = "20px system-ui, sans-serif";
    y = drawWrappedText(ctx, value || "-", 104, y, 790, 28);
    y += 22;
  }

  ctx.fillStyle = inkMuted;
  ctx.font = "14px system-ui, sans-serif";
  ctx.fillText(dict.footerPrivacy, 104, canvas.height - 32);

  canvas.toBlob((blob) => {
    if (!blob) {
      return;
    }
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "ek-line-mistake-card.png";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, "image/png");
}

function resetToStart() {
  clearError();
  revokePhotoUrls(state.selectedPhotos);
  revokePhotoUrls(state.sessionPreviewUrls.map((u) => ({ previewUrl: u })));
  state.selectedPhotos = [];
  state.sessionPreviewUrls = [];
  state.sampleName = null;
  state.sampleSnapshotLines = [];
  state.lastTutorMessage = "";
  state.confirmDraftQuestion = "";
  state.confirmDraftItems = [];
  state.pendingPrefillQuestion = "";
  state.session3dOpen = false;
  el.photoInput.value = "";
  renderSelectedPhotos();
  renderView(null, true);
}

let photoPickSeq = 0;

async function acceptPickedFiles(fileList) {
  if (state.busy) {
    return;
  }
  clearError();
  const files = Array.from(fileList || []).filter((f) => f && f.size >= 0);
  if (files.length === 0) {
    return;
  }
  const dict = t();
  if (files.length > MAX_PHOTOS) {
    showError(dict.errTooManyPhotos, false);
  }
  const seq = ++photoPickSeq;
  const picked = files.slice(0, MAX_PHOTOS);
  const prepared = await Promise.all(picked.map((f) => preparePhotoForUpload(f)));
  if (seq !== photoPickSeq || state.busy) {
    revokePhotoUrls(prepared);
    return;
  }
  revokePhotoUrls(state.selectedPhotos);
  state.selectedPhotos = prepared;
  renderSelectedPhotos();
}

// Event bindings
el.langEn.addEventListener("click", () => {
  state.language = "en";
  persistPrefs();
  applyTranslations();
});

el.langHinglish.addEventListener("click", () => {
  state.language = "hinglish";
  persistPrefs();
  applyTranslations();
});

for (const dot of el.themeDots) {
  dot.addEventListener("click", () => {
    applyTheme(dot.dataset.themeChoice || "parchment", true);
  });
}

if (el.btnBackdropMenu && el.backdropPopover) {
  el.btnBackdropMenu.addEventListener("click", (event) => {
    event.stopPropagation();
    setBackdropPopoverOpen(el.backdropPopover.hidden);
  });
  if (el.btnPopoverClose) {
    el.btnPopoverClose.addEventListener("click", () => {
      setBackdropPopoverOpen(false, true);
    });
  }
  document.addEventListener("click", (event) => {
    if (!el.backdropPopover.hidden && el.backdropControl && !el.backdropControl.contains(event.target)) {
      setBackdropPopoverOpen(false);
    }
  });
}

for (const chip of el.bgStyleChips) {
  chip.addEventListener("click", () => {
    const choice = chip.dataset.bgStyleChoice;
    if (VALID_BG_STYLES.has(choice)) {
      state.bgStyle = choice;
      applyBackdropPersonalization(true);
    }
  });
}

for (const chip of el.moodChips) {
  chip.addEventListener("click", () => {
    const choice = chip.dataset.moodChoice;
    if (VALID_TIME_MOODS.has(choice)) {
      state.timeMood = choice;
      applyBackdropPersonalization(true);
    }
  });
}

for (const chip of el.intensityChips) {
  chip.addEventListener("click", () => {
    const choice = chip.dataset.intensityChoice;
    if (VALID_BG_INTENSITIES.has(choice)) {
      state.bgIntensity = choice;
      applyBackdropPersonalization(true);
    }
  });
}

el.btnFxToggle.addEventListener("click", () => {
  applyFxPreference(!state.fxEnabled);
});

for (const pill of el.modePills) {
  pill.addEventListener("click", () => {
    setSceneMode(pill.dataset.sceneMode || "aarav");
  });
}

if (el.btnHeroSpin) {
  el.btnHeroSpin.addEventListener("click", () => {
    state.heroAutoSpin = !state.heroAutoSpin;
    heroScene.setAutoSpin(state.heroAutoSpin);
    el.btnHeroSpin.setAttribute("aria-pressed", String(state.heroAutoSpin));
    const dict = t();
    el.btnHeroSpin.setAttribute("aria-label", state.heroAutoSpin ? dict.spinPause : dict.spinPlay);
  });
}

if (el.btnHeroReset) {
  el.btnHeroReset.addEventListener("click", () => {
    heroScene.resetView();
  });
}

if (el.stageEqInput) {
  el.stageEqInput.addEventListener("input", (event) => {
    const val = event.target.value.trim();
    if (!val) {
      setSceneMode(state.sceneMode);
      return;
    }
    for (const pill of el.modePills) {
      pill.classList.remove("is-active");
    }
    setText(el.stage3dEq, formatPrettyMath(val));
    syncDynamicEquationContext(val, "custom");
  });
}

if (el.stageEqForm) {
  el.stageEqForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const typed = el.stageEqInput ? el.stageEqInput.value.trim() : "";
    state.pendingPrefillQuestion = typed || SCENE_EQ_RAW[state.sceneMode] || "";
    void startSession({ photos: [], sample: "" });
  });
}

if (el.btnToggleSession3d) {
  el.btnToggleSession3d.addEventListener("click", () => {
    state.session3dOpen = !state.session3dOpen;
    const dict = t();
    el.session3dDrawer.hidden = !state.session3dOpen;
    el.btnToggleSession3d.setAttribute("aria-expanded", String(state.session3dOpen));
    setText(
      el.btnToggleSession3d,
      state.session3dOpen ? dict.toggleSession3dHide : dict.toggleSession3dShow
    );
    if (state.session3dOpen) {
      const q = state.view?.question || state.activeEquation;
      syncDynamicEquationContext(q, "custom");
      sessionScene.setAutoSpin(state.session3dAutoSpin);
      sessionScene.setEnabled(state.fxEnabled && !prefersReducedMotion());
      sessionScene.resize();
    } else {
      sessionScene.setEnabled(false);
    }
  });
}

if (el.btnSession3dSpin) {
  el.btnSession3dSpin.addEventListener("click", () => {
    state.session3dAutoSpin = !state.session3dAutoSpin;
    sessionScene.setAutoSpin(state.session3dAutoSpin);
    el.btnSession3dSpin.setAttribute("aria-pressed", String(state.session3dAutoSpin));
    const dict = t();
    el.btnSession3dSpin.setAttribute(
      "aria-label",
      state.session3dAutoSpin ? dict.spinPause : dict.spinPlay
    );
  });
}

if (el.btnSession3dReset) {
  el.btnSession3dReset.addEventListener("click", () => {
    sessionScene.resetView();
  });
}

el.btnVisual2d.addEventListener("click", () => applyVisualPerspective("2d"));
el.btnVisual3d.addEventListener("click", () => applyVisualPerspective("3d"));

el.btnResetTop.addEventListener("click", resetToStart);
el.btnStartAnother.addEventListener("click", resetToStart);
el.btnErrorDismiss.addEventListener("click", clearError);

el.btnErrorFallback.addEventListener("click", () => {
  clearError();
  revokePhotoUrls(state.selectedPhotos);
  state.selectedPhotos = [];
  el.photoInput.value = "";
  renderSelectedPhotos();
  void startSession({ photos: [], sample: "" });
});

el.photoInput.addEventListener("change", (event) => {
  void acceptPickedFiles(event.target.files);
});

if (el.dropzoneBox) {
  ["dragenter", "dragover"].forEach((evt) => {
    el.dropzoneBox.addEventListener(evt, (e) => {
      e.preventDefault();
      if (!state.busy) {
        el.dropzoneBox.classList.add("is-dragover");
      }
    });
  });
  el.dropzoneBox.addEventListener("dragleave", (e) => {
    e.preventDefault();
    if (e.relatedTarget && el.dropzoneBox.contains(e.relatedTarget)) {
      return;
    }
    el.dropzoneBox.classList.remove("is-dragover");
  });
  el.dropzoneBox.addEventListener("drop", (e) => {
    e.preventDefault();
    el.dropzoneBox.classList.remove("is-dragover");
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      el.photoInput.value = "";
      void acceptPickedFiles(e.dataTransfer.files);
    }
  });
}

el.uploadForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (state.selectedPhotos.length === 0) {
    return;
  }
  void startSession({ photos: state.selectedPhotos, sample: "" });
});

el.btnTypeInstead.addEventListener("click", () => {
  state.pendingPrefillQuestion = "";
  void startSession({ photos: [], sample: "" });
});

for (const btn of el.sampleBtns) {
  btn.addEventListener("click", () => {
    const sample = btn.dataset.sample || "";
    if (sample) {
      void startSession({ photos: [], sample });
    }
  });
  btn.addEventListener("pointerenter", () => {
    if (el.stageEqInput && el.stageEqInput.value.trim()) return;
    const sample = btn.dataset.sample || "";
    if (SCENE_EQ_LABELS[sample]) {
      setSceneMode(sample);
    }
  });
  btn.addEventListener("focus", () => {
    if (el.stageEqInput && el.stageEqInput.value.trim()) return;
    const sample = btn.dataset.sample || "";
    if (SCENE_EQ_LABELS[sample]) {
      setSceneMode(sample);
    }
  });
}

el.confirmQuestion.addEventListener("input", (event) => {
  state.confirmDraftQuestion = event.target.value;
  updatePrettyPreview(state.confirmDraftQuestion, el.confirmQuestionPretty);
  if (state.confirmDraftQuestion.trim()) {
    syncDynamicEquationContext(state.confirmDraftQuestion, "custom");
  }
});

el.turnInput.addEventListener("input", (event) => {
  updatePrettyPreview(event.target.value, el.turnPrettyPreview);
});

el.btnAddLine.addEventListener("click", () => {
  if (state.confirmDraftItems.length >= MAX_LINES) {
    return;
  }
  state.confirmDraftItems.push({ text: "", unsureTokens: [] });
  renderConfirmLines();
  const inputs = el.confirmLinesList.querySelectorAll("input");
  const last = inputs[inputs.length - 1];
  if (last) {
    last.focus();
  }
});

el.confirmForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void submitConfirm();
});

el.turnForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!state.view) {
    return;
  }
  const dict = t();
  const value = el.turnInput.value.trim();
  if (!value) {
    showError(dict.errNeedInput, false);
    el.turnInput.focus();
    return;
  }
  const kind = state.view.input === "number" ? "number" : "line";
  void sendTurn(kind, value);
});

el.mathKeypad.addEventListener("click", (event) => {
  const btn = event.target.closest("button");
  if (!btn) {
    return;
  }
  if (btn.dataset.action === "backspace") {
    backspaceAtCursor();
    return;
  }
  if (typeof btn.dataset.insert === "string") {
    insertAtCursor(btn.dataset.insert);
  }
});

el.btnIdk.addEventListener("click", () => {
  void sendTurn("idk", "");
});

el.btnTellMe.addEventListener("click", () => {
  void sendTurn("tell_me", "");
});

el.btnDownloadCard.addEventListener("click", downloadMistakeCardPng);

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    if (el.backdropPopover && !el.backdropPopover.hidden) {
      setBackdropPopoverOpen(false, true);
      return;
    }
    if (!el.errorBanner.hidden) {
      clearError();
    }
  }
});

if (typeof window.matchMedia === "function") {
  const reducedMotionMql = window.matchMedia("(prefers-reduced-motion: reduce)");
  if (typeof reducedMotionMql.addEventListener === "function") {
    reducedMotionMql.addEventListener("change", () => {
      applyFxPreference(state.fxEnabled);
    });
  }
}

// Attach 3D tilt interaction to curated cards & CSS 3D stage pointer parallax
for (const tiltEl of document.querySelectorAll(".tilt-card")) {
  attach3DTilt(tiltEl, 4.5);
}
if (el.visual3dStage) {
  attach3DTilt(el.visual3dStage, 4);
}
attachBackdropParallax(el.bgStage);

// Keep Auto time-of-day mood fresh if left open across day/evening boundary
window.setInterval(() => {
  if (state.timeMood === "auto") {
    applyBackdropPersonalization(false);
  }
}, 60000);

// Initialize theme, FX, 3D scene, backdrop personalization, translations, and view
applyTheme(state.theme, false);
applyFxPreference(state.fxEnabled);
setSceneMode(state.sceneMode);
applyTranslations();
renderView(null, true);
