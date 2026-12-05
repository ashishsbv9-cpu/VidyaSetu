export type ClassroomLang = "en" | "hi" | "kn";

export interface ClassroomCopy {
  panelTitle: string;
  panelSubtitle: string;
  expand: string;
  collapse: string;
  createTitle: string;
  subjectLabel: string;
  topicLabel: string;
  gradeLabel: string;
  sectionLabel: string;
  createBtn: string;
  creating: string;
  codeCreated: string;
  copyCode: string;
  copied: string;
  filterGrade: string;
  filterSubject: string;
  filterTopic: string;
  selectClassroom: string;
  noClassrooms: string;
  todaysAction: string;
  whoNeedsHelp: string;
  noFlagged: string;
  teachTomorrow: string;
  noMisconceptions: string;
  studentsAffected: string;
  studentProgress: string;
  misconceptionChart: string;
  downloadCsv: string;
  printReport: string;
  loading: string;
  enrolled: string;
  active: string;
  avgDelta: string;
  routesUsed: string;
  colStudent: string;
  colPre: string;
  colPost: string;
  colDelta: string;
  colAttempts: string;
  colTopMisc: string;
  colStatus: string;
  statusMap: Record<string, string>;
  // Student SubjectJoinPanel
  joinTitle: string;
  joinSubtitle: string;
  joinPlaceholder: string;
  joinBtn: string;
  joining: string;
  joinedSubjects: string;
  noJoinedSubjects: string;
  studyMaterials: string;
  approvedWorksheets: string;
  printWorksheet: string;
  startQuizTutor: string;
  offlineMaterials: string;
  fallbackNotice: string;
}

export const CLASSROOM_I18N: Record<ClassroomLang, ClassroomCopy> = {
  en: {
    panelTitle: "Classroom Join Codes & Monitoring",
    panelSubtitle: "Create subject codes, track enrolled progress, and view Today's Action insights.",
    expand: "Open Classroom Monitor",
    collapse: "Hide",
    createTitle: "Create Classroom Join Code",
    subjectLabel: "Subject Name",
    topicLabel: "Topic",
    gradeLabel: "Grade (optional)",
    sectionLabel: "Section (optional)",
    createBtn: "Create Classroom Code",
    creating: "Creating...",
    codeCreated: "Join Code Ready:",
    copyCode: "Copy Code",
    copied: "Copied!",
    filterGrade: "Filter grade",
    filterSubject: "Filter subject",
    filterTopic: "Filter topic",
    selectClassroom: "Select Classroom",
    noClassrooms: "No classrooms created yet.",
    todaysAction: "Today's Action",
    whoNeedsHelp: "Who Needs Help Right Now",
    noFlagged: "No students flagged right now.",
    teachTomorrow: "Teach Tomorrow",
    noMisconceptions: "No repeated misconceptions recorded yet.",
    studentsAffected: "students affected",
    studentProgress: "Enrolled Student Progress",
    misconceptionChart: "Misconception Distribution (M1–M5)",
    downloadCsv: "Download CSV",
    printReport: "Print Report",
    loading: "Loading classroom data...",
    enrolled: "Enrolled",
    active: "Active",
    avgDelta: "Avg Gain",
    routesUsed: "Routes / Avg Latency",
    colStudent: "Student",
    colPre: "Pre",
    colPost: "Post",
    colDelta: "Delta",
    colAttempts: "Attempts",
    colTopMisc: "Top Misc",
    colStatus: "Status",
    statusMap: {
      not_started: "Not Started",
      needs_help: "Needs Help",
      improving: "Improving",
      in_progress: "In Progress",
    },
    joinTitle: "Join Classroom by Code",
    joinSubtitle: "Enter your teacher's 6-character code to view subject study materials.",
    joinPlaceholder: "6-char code (e.g. MATH6X)",
    joinBtn: "Join Class",
    joining: "Joining...",
    joinedSubjects: "Your Joined Subjects",
    noJoinedSubjects: "No subjects joined yet.",
    studyMaterials: "Study Materials",
    approvedWorksheets: "Approved Worksheets",
    printWorksheet: "Print Worksheet",
    startQuizTutor: "Start Questions & Tutor →",
    offlineMaterials: "Reconnect to load classroom materials.",
    fallbackNotice: "Showing all available enabled materials for this classroom.",
  },
  hi: {
    panelTitle: "कक्षा जॉइन कोड और निगरानी",
    panelSubtitle: "विषय कोड बनाएँ, नामांकित छात्रों की प्रगति देखें और आज की कार्य योजना पाएं।",
    expand: "कक्षा मॉनिटर खोलें",
    collapse: "छुपाएँ",
    createTitle: "कक्षा जॉइन कोड बनाएँ",
    subjectLabel: "विषय का नाम",
    topicLabel: "अध्याय / विषय",
    gradeLabel: "कक्षा (वैकल्पिक)",
    sectionLabel: "सेक्शन (वैकल्पिक)",
    createBtn: "कोड बनाएँ",
    creating: "बन रहा है...",
    codeCreated: "जॉइन कोड तैयार है:",
    copyCode: "कोड कॉपी करें",
    copied: "कॉपी हो गया!",
    filterGrade: "कक्षा फ़िल्टर",
    filterSubject: "विषय फ़िल्टर",
    filterTopic: "टॉपिक फ़िल्टर",
    selectClassroom: "कक्षा चुनें",
    noClassrooms: "अभी कोई कक्षा नहीं बनी है।",
    todaysAction: "आज की मुख्य कार्रवाई",
    whoNeedsHelp: "अभी किसे मदद की ज़रूरत है",
    noFlagged: "अभी किसी छात्र को विशेष सहायता की आवश्यकता नहीं है।",
    teachTomorrow: "कल क्या पढ़ाएँ",
    noMisconceptions: "अभी कोई दोहराई गई भ्रांति दर्ज नहीं है।",
    studentsAffected: "छात्र प्रभावित",
    studentProgress: "नामांकित छात्रों की प्रगति",
    misconceptionChart: "भ्रांति वितरण (M1–M5)",
    downloadCsv: "CSV डाउनलोड करें",
    printReport: "रिपोर्ट प्रिंट करें",
    loading: "कक्षा डेटा लोड हो रहा है...",
    enrolled: "नामांकित",
    active: "सक्रिय",
    avgDelta: "औसत सुधार",
    routesUsed: "रूट / औसत विलंब",
    colStudent: "छात्र",
    colPre: "प्री",
    colPost: "पोस्ट",
    colDelta: "अंतर",
    colAttempts: "प्रयास",
    colTopMisc: "मुख्य भ्रांति",
    colStatus: "स्थिति",
    statusMap: {
      not_started: "शुरू नहीं",
      needs_help: "मदद चाहिए",
      improving: "सुधार हो रहा है",
      in_progress: "प्रगति में",
    },
    joinTitle: "कोड से कक्षा में जुड़ें",
    joinSubtitle: "अध्ययन सामग्री देखने के लिए शिक्षक का 6-अक्षर वाला कोड दर्ज करें।",
    joinPlaceholder: "6-अक्षर कोड (जैसे MATH6X)",
    joinBtn: "जुड़ें",
    joining: "जुड़ रहे हैं...",
    joinedSubjects: "आपके जुड़े हुए विषय",
    noJoinedSubjects: "अभी कोई विषय नहीं जुड़ा है।",
    studyMaterials: "अध्ययन सामग्री",
    approvedWorksheets: "स्वीकृत अभ्यास पत्र",
    printWorksheet: "प्रिंट करें",
    startQuizTutor: "प्रश्न और ट्यूटर शुरू करें →",
    offlineMaterials: "सामग्री लोड करने के लिए पुनः कनेक्ट करें।",
    fallbackNotice: "इस कक्षा के लिए उपलब्ध सभी सक्रिय सामग्री दिखाई जा रही है।",
  },
  kn: {
    panelTitle: "ತರಗತಿ ಸೇರ್ಪಡೆ ಕೋಡ್ ಮತ್ತು ಮೇಲ್ವಿಚಾರಣೆ",
    panelSubtitle: "ವಿಷಯ ಕೋಡ್‌ಗಳನ್ನು ರಚಿಸಿ, ವಿದ್ಯಾರ್ಥಿಗಳ ಪ್ರಗತಿ ನೋಡಿ ಮತ್ತು ಇಂದಿನ ಕ್ರಮಗಳನ್ನು ಪಡೆಯಿರಿ.",
    expand: "ತರಗತಿ ಮಾನಿಟರ್ ತೆರೆಯಿರಿ",
    collapse: "ಮರೆಮಾಡಿ",
    createTitle: "ತರಗತಿ ಸೇರ್ಪಡೆ ಕೋಡ್ ರಚಿಸಿ",
    subjectLabel: "ವಿಷಯದ ಹೆಸರು",
    topicLabel: "ಅಧ್ಯಾಯ / ವಿಷಯ",
    gradeLabel: "ತರಗತಿ (ಐಚ್ಛಿಕ)",
    sectionLabel: "ವಿಭಾಗ (ಐಚ್ಛಿಕ)",
    createBtn: "ಕೋಡ್ ರಚಿಸಿ",
    creating: "ರಚಿಸಲಾಗುತ್ತಿದೆ...",
    codeCreated: "ಸೇರ್ಪಡೆ ಕೋಡ್ ಸಿದ್ಧವಾಗಿದೆ:",
    copyCode: "ಕೋಡ್ ನಕಲಿಸಿ",
    copied: "ನಕಲಿಸಲಾಗಿದೆ!",
    filterGrade: "ತರಗತಿ ಫಿಲ್ಟರ್",
    filterSubject: "ವಿಷಯ ಫಿಲ್ಟರ್",
    filterTopic: "ಟಾಪಿಕ್ ಫಿಲ್ಟರ್",
    selectClassroom: "ತರಗತಿ ಆಯ್ಕೆಮಾಡಿ",
    noClassrooms: "ಇನ್ನೂ ಯಾವುದೇ ತರಗತಿ ರಚಿಸಲಾಗಿಲ್ಲ.",
    todaysAction: "ಇಂದಿನ ಪ್ರಮುಖ ಕ್ರಮಗಳು",
    whoNeedsHelp: "ಈಗ ಯಾರಿಗೆ ಸಹಾಯ ಬೇಕು",
    noFlagged: "ಈಗ ಯಾವುದೇ ವಿದ್ಯಾರ್ಥಿಗೆ ತುರ್ತು ಸಹಾಯದ ಅಗತ್ಯವಿಲ್ಲ.",
    teachTomorrow: "ನಾಳೆ ಕಲಿಸಬೇಕಾದದ್ದು",
    noMisconceptions: "ಇನ್ನೂ ಯಾವುದೇ ಪುನರಾವರ್ತಿತ ತಪ್ಪು ಕಲ್ಪನೆಗಳಿಲ್ಲ.",
    studentsAffected: "ವಿದ್ಯಾರ್ಥಿಗಳು ಪ್ರಭಾವಿತರಾಗಿದ್ದಾರೆ",
    studentProgress: "ನೋಂದಾಯಿತ ವಿದ್ಯಾರ್ಥಿಗಳ ಪ್ರಗತಿ",
    misconceptionChart: "ತಪ್ಪು ಕಲ್ಪನೆಗಳ ಹಂಚಿಕೆ (M1–M5)",
    downloadCsv: "CSV ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ",
    printReport: "ವರದಿ ಮುದ್ರಿಸಿ",
    loading: "ತರಗತಿ ಮಾಹಿತಿ ಲೋಡ್ ಆಗುತ್ತಿದೆ...",
    enrolled: "ನೋಂದಾಯಿತ",
    active: "ಸಕ್ರಿಯ",
    avgDelta: "ಸರಾಸರಿ ಪ್ರಗತಿ",
    routesUsed: "ಮಾರ್ಗಗಳು / ಸರಾಸರಿ ವಿಳಂಬ",
    colStudent: "ವಿದ್ಯಾರ್ಥಿ",
    colPre: "ಪೂರ್ವ",
    colPost: "ನಂತರ",
    colDelta: "ವ್ಯತ್ಯಾಸ",
    colAttempts: "ಪ್ರಯತ್ನಗಳು",
    colTopMisc: "ಮುಖ್ಯ ತಪ್ಪು",
    colStatus: "ಸ್ಥಿತಿ",
    statusMap: {
      not_started: "ಪ್ರಾರಂಭಿಸಿಲ್ಲ",
      needs_help: "ಸಹಾಯ ಬೇಕು",
      improving: "ಸುಧಾರಣೆಯಾಗುತ್ತಿದೆ",
      in_progress: "ಪ್ರಗತಿಯಲ್ಲಿದೆ",
    },
    joinTitle: "ಕೋಡ್ ಮೂಲಕ ತರಗತಿಗೆ ಸೇರಿ",
    joinSubtitle: "ಅಧ್ಯಯನ ಸಾಮಗ್ರಿಗಳನ್ನು ನೋಡಲು ಶಿಕ್ಷಕರ 6-ಅಕ್ಷರಗಳ ಕೋಡ್ ನಮೂದಿಸಿ.",
    joinPlaceholder: "6-ಅಕ್ಷರ ಕೋಡ್ (ಉದಾ. MATH6X)",
    joinBtn: "ಸೇರಿ",
    joining: "ಸೇರಲಾಗುತ್ತಿದೆ...",
    joinedSubjects: "ನೀವು ಸೇರಿದ ವಿಷಯಗಳು",
    noJoinedSubjects: "ಇನ್ನೂ ಯಾವುದೇ ವಿಷಯಕ್ಕೆ ಸೇರಿಲ್ಲ.",
    studyMaterials: "ಅಧ್ಯಯನ ಸಾಮಗ್ರಿಗಳು",
    approvedWorksheets: "ಅನುಮೋದಿತ ಕಾರ್ಯಪತ್ರಗಳು",
    printWorksheet: "ಮುದ್ರಿಸಿ",
    startQuizTutor: "ಪ್ರಶ್ನೆಗಳು ಮತ್ತು ಟ್ಯೂಟರ್ ಪ್ರಾರಂಭಿಸಿ →",
    offlineMaterials: "ಸಾಮಗ್ರಿಗಳನ್ನು ಲೋಡ್ ಮಾಡಲು ಮರುಸಂಪರ್ಕಿಸಿ.",
    fallbackNotice: "ಈ ತರಗತಿಗೆ ಲಭ್ಯವಿರುವ ಎಲ್ಲಾ ಸಕ್ರಿಯ ಸಾಮಗ್ರಿಗಳನ್ನು ತೋರಿಸಲಾಗುತ್ತಿದೆ.",
  },
};

export function getClassroomCopy(lang: string | undefined): ClassroomCopy {
  if (lang === "hi") return CLASSROOM_I18N.hi;
  if (lang === "kn") return CLASSROOM_I18N.kn;
  return CLASSROOM_I18N.en;
}
