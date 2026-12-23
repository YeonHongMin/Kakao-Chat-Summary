# 01. Product Requirements Document (PRD)

## 1. 제품 개요

### 1.1 제품명
**KakaoTalk Chat Summarizer** (카카오톡 대화 요약기)

### 1.2 목적
카카오톡에서 내보낸 대화 텍스트 파일을 분석하여, 다양한 LLM을 활용해 날짜별로 체계적인 요약 리포트를 자동 생성하는 **데스크톱 GUI 애플리케이션**입니다.

### 1.3 대상 사용자
- 오픈채팅방 관리자 및 참여자
- 스터디/커뮤니티 운영자
- 대화 내용을 정리하고 아카이빙하려는 사용자

---

## 2. 핵심 기능

### 2.1 데스크톱 GUI 애플리케이션
- **PySide6 기반** 네이티브 데스크톱 앱
- **카카오톡 스타일** UI (노란색 테마)
- **탭 인터페이스**: 대시보드, 날짜별 상세 분석, URL 정보, 기타 (지연 로딩 적용)
- **성능 최적화**: 대용량 데이터 로딩 시 UI 멈춤 방지 (지연 로딩 + 통계·파일 I/O·업로드 후속 처리 백그라운드 워커, 벌크 `INSERT OR IGNORE` 업로드 고속화 v2.9.20–22)
- **초기 설정 온보딩**: `.env.local`이 없거나 API 키가 미설정된 상태에서도 정상 기동 후 설정 안내 팝업 제공 (v2.9.23)
- **실시간 진행률 표시** 및 취소 기능 (상세 분석 4레인 `ElidedLabel` 상태바 v2.9.25 · 아카이브 고속 백업 v2.9.26)

### 2.2 다중 LLM 지원
| Provider | 모델 | 환경변수 | 비고 |
|----------|------|----------|------|
| Z.AI GLM | glm-5.2 | `ZAI_API_KEY` | 1M context, 장문 분석 |
| OpenAI | gpt-4o-mini | `OPENAI_API_KEY` | ⚠️ Rate Limit |
| MiniMax | MiniMax-M3 | `MINIMAX_API_KEY` | **기본, 권장** (출력 131K, `reasoning_effort="low"`) |
| DeepSeek | deepseek-v4-flash | `DEEPSEEK_API_KEY` | 1M context, 공식 API (출력 131K) |
| CommandCode | deepseek/deepseek-v4.1-flash | `COMMANDCODE_API_KEY` | 1M context, 출력 131K (v2.9.24) |
| OpenCode Go | deepseek-v4.1-flash | `OPENCODE_API_KEY` | 1M context, 출력 131K, `x-opencode-session` 라우팅 (v2.9.26) |
| Perplexity | sonar | `PERPLEXITY_API_KEY` | |
| Grok | grok-4-1-fast-non-reasoning | `XAI_API_KEY` | 2M context |
| OpenRouter | (OPENROUTER_MODEL) | `OPENROUTER_API_KEY` | 기본 grok-4.1-fast |
| Kilo | (KILO_MODEL) | `KILO_API_KEY` | 기본 x-ai/grok-4.1-fast |
| Xiaomi MiMo | mimo-v2.5-pro | `MIMO_API_KEY` | 1M context |
| Ollama | (OLLAMA_MODEL) | (없음) | 로컬 LLM |

> 📌 **API 호환성**: 모든 LLM 제공자는 **OpenAI 호환 API** 형식을 사용합니다.

### 2.3 채팅방 관리
- **채팅방 생성** (Enter 키로 즉시 생성 가능)
- **채팅방 삭제** (파일 메뉴 → 현재 선택된 채팅방 삭제)
  - **💾 백업 후 완전 삭제 (권장, v2.9.15)**: `data/backup/`에 채팅방 백업 후 DB + 파일(원본/상세분석/URL) 모두 삭제 — 고아 디렉터리 방지
  - **🗑️ DB만 삭제**: DB 데이터만 삭제, 파일 유지 (`누락 채팅방 DB 추가`로 복구 가능)
- **파일 업로드** (카카오톡 내보내기 .txt / .csv, 대기열 순차 처리 및 벌크 DB 저장 v2.9.19–22)
- **전체 채팅방 일괄 업로드 (`도구 → 📤 일괄 업로드...`, `Ctrl+Shift+O`, v2.9.26)**:
  - 등록된 전체 채팅방을 나열하고 `upload/` 폴더 내 이름이 비슷한 최신 대화 파일을 1:1 자동 매칭(한글 자모 분해 유사도 + 기호 정규화)
  - 사용자 확인 및 행별 파일 수동 변경/해제 후 원클릭 일괄 업로드, 완료 시 스크롤 결과 다이얼로그 표시
- **중복 메시지 자동 처리**
- **채팅방별 통계** (메시지 수, 참여자 수, 요약 수)

### 2.4 대화 파싱 (Parsing)
- 카카오톡 내보내기 텍스트 파일(.txt) 및 CSV 파일(.csv) 읽기
- 다양한 내보내기 형식 지원 (PC/Mac, 모바일, 심플 형식)
- 날짜별 메시지 그룹화

### 2.5 LLM 기반 상세 분석 (Detail Summary, v2.9.0 이후)
- **상세 분석 HTML 생성**: Markdown 요약 대신 구조화된 HTML 리포트
- 다크 테마 디자인으로 시각적 정리
- 토픽별 심층 분석:
  - 🔑 핵심 키워드 TOP 20 (대화에 실제 등장한 키워드)
  - 💭 주요 토픽별 심층 분석 — 같은 주제만 1개로 묶고, 잡담은 흡수. 서로 다른 논의는 합치지 않음 (v2.9.17)
  - 🔗 토픽 근거(`<li>`)에 공유 URL의 🔗 + 하단 「공유된 URL 모음」
  - 💭 감정/온도 분석
  - 💡 핵심 시사점
- **스마트 생성**: 새 날짜 또는 업데이트된 날짜만 상세 분석 생성
- **LLM 응답 완결성 검증**: 필수 섹션 누락, 최소 길이 검증
- **추론 내용 자동 제거**: `<think>` 태그 및 본문 이전 추론 텍스트 제거
- **한자/일본어 후처리**: 자동 변환 및 제거 (v2.8.2)
- **출력 잘림 자동 복구 & 대용량 분할 요약 (v2.9.24)**:
  - `finish_reason == "length"` 발생 시 잘린 지점부터 최대 3회 자동 이어쓰기(Continuation)
  - 초대용량 대화(`>240K chars`)는 줄 경계 시간순 분할 요약 후 토픽 번호 재정렬 병합
  - 깨진 헤딩 닫힘 태그(`<h2>...</h>`, `</hp>`) 자동 정규화 (`sanitize_heading_tags`)
- **원본 대화 URL 100% 무손실 보강 (v2.9.24)**: LLM 출력에서 누락된 원본 `_full.md`의 URL을 생성 시(`ensure_all_raw_urls_in_html`)와 URL 동기화 시 양쪽에서 자동 복구
- **전체 채팅방 일괄 생성**: 모든 채팅방을 한 번에 상세 분석 생성 (Ctrl+Shift+G)
- **병렬 LLM 상세 분석 (v2.9.16, v2.9.25 4레인 확장)**:
  - 채팅방 레인(Lane) 1~4개 동시 실행 (기본 4레인)
  - 다중 LLM 모델 체크 시 채팅방에 라운드로빈 배정 (단일 모델 선택 시에도 4레인 동시 실행)
  - 같은 제공자는 동시 4건 상한 (`LLMProvider.max_concurrency = 4`, v2.9.25)
  - 레인은 파일 저장만 수행, DB 쓰기는 코디네이터 단독 직렬 (NFS SQLite 안전)
  - 방 완료 즉시 해당 방 URL 자동 동기화, 하단 상태바 `ElidedLabel`로 우측 진행바·취소 버튼 가림 방지
- **토픽 병합·본문 링크 (v2.9.17)**:
  - 같은 도구·개념·이슈는 1개 토픽으로 통합. 인사/잡담은 연관 토픽에 흡수
  - 깃허브·웹·기사가 논의된 토픽의 근거 끝에 `<a href="실제URL">🔗</a>` 필수
  - LLM이 본문 링크를 빼먹어도 `auto_link_topics_in_html`이 레포명·도메인 키워드로 보정

### 2.6 URL 추출 (URL Extraction, v2.9.0 이후)
- **상세 분석 HTML에서 자동 추출**: `<a href>` 태그 + `url-card` 구조 파싱
- **멀티스레드 병렬 수집 (v2.9.15)**: 상세 분석 HTML 파일을 `ThreadPoolExecutor`로 병렬 로드 — NFS 환경 URL 동기화 10배~50배 고속화
- 토픽별 근거와 함께 URL 표시 (설명, 시사점, 활용 방법 포함)
- URL 정규화 및 중복 제거 (특수문자, fragment, trailing slash 제거)
- 3개 섹션으로 분류 및 표시:
  - 📌 최근 3일 / 최근 1주 / 전체 (화면 표시는 섹션당 최대 50개, v2.9.10)
- DB + 파일 이중 저장 (동기화/복구 가능)
- **작업 표시줄 개선**: 동기화 진행 상황이 명확하게 표시 (v2.9.2)
- **전체 채팅방 일괄 URL 동기화**: 모든 채팅방의 URL을 한 번에 수집 (Ctrl+Shift+U)

### 2.7 데이터 복구 & 백업 (도구 메뉴)
- **파일 기반 저장**: original/, detail_summary/, url/ 디렉터리에 일별 저장
- **백업/복원**:
  - `💾 전체 백업` (`Ctrl+B`): DB(4MB 스트림 복사) + 전체 소형 파일을 `os.scandir` 16스레드 스캔 및 24스레드 병렬 읽기로 단일 `files_archive.zip`(`compresslevel=1`)에 스트리밍 백업 (`data/backup/<timestamp>/`, NAS 백업 약 1분 내외, 취소 시 0.1초 즉시 정리, v2.9.26)
  - `💾 채팅방 백업`: 선택된 채팅방만 단일 `files_archive.zip` 아카이브로 고속 백업
  - `📂 전체 백업에서 복원`: 신규 ZIP 아카이브 및 기존 폴더형 백업 모두 100% 호환 복원 (WAL/SHM 정리, 복원 전 DB 연결 해제)
  - `📂 채팅방 복원`: 신규 ZIP 아카이브 및 기존 폴더형 백업에서 특정 채팅방만 복원 (`detail_summary` 포함 목록)
  - 백업·복원·DB 복구·업로드는 동시에 실행되지 않음 (`_busy_guard`)
- **파일↔DB 동기화**:
  - `🔄 파일에서 DB 재구축`: 파일에서 DB 재생성 (파괴적, 기존 DB 삭제)
  - `🔄 누락 채팅방 DB 추가`: 파일에 있지만 DB에 없는 채팅방만 추가 (비파괴적)

---

## 3. 데이터 저장 구조

### 3.1 SQLite 데이터베이스
| 테이블 | 설명 |
|--------|------|
| `chat_rooms` | 채팅방 정보 |
| `messages` | 메시지 (날짜, 발신자, 내용) |
| `summaries` | 날짜별 요약 결과 |
| `urls` | 추출된 URL 목록 |
| `sync_logs` | 동기화 로그 |

### 3.2 파일 저장소 (v2.9.0 이후)
```
data/
├── original/<채팅방>/<채팅방>_YYYYMMDD_full.md       # 원본 대화
├── detail_summary/<채팅방>/<채팅방>_YYYYMMDD_detail.html  # 상세 분석 (현재)
├── summary/<채팅방>/<채팅방>_YYYYMMDD_summary.md    # 기본 요약 (레거시, 읽기만)
└── url/<채팅방>/                                     # URL 목록
    ├── <채팅방>_urls_recent.md                      # 최근 3일
    ├── <채팅방>_urls_weekly.md                      # 최근 1주
    └── <채팅방>_urls_all.md                         # 전체
```
> 📌 **주의**: `data/summary/` 디렉터리는 레거시입니다. v2.9.0부터 모든 요약은 `data/detail_summary/` HTML로 생성됩니다.

---

## 4. 기술 스택

| 구분 | 기술 |
|------|------|
| 언어 | Python 3.11+ |
| GUI | PySide6 (Qt for Python) |
| 데이터베이스 | SQLite + SQLAlchemy ORM |
| LLM API | GLM, OpenAI, MiniMax, DeepSeek, CommandCode, OpenCode Go, Perplexity, Grok, OpenRouter, Kilo, MiMo, Ollama |
| HTTP 클라이언트 | requests |
| 환경 설정 | python-dotenv |
| 파일 처리 | pathlib |
| 로깅 | logging (logs/ 디렉터리에 날짜별 상세 기록) |
| 스레드 안전 | 워커별 독립 DB 인스턴스 (v2.4.0) |

### 4.2 스레드 안전성 (v2.4.0+)
- **백그라운드 워커**(`FileUploadWorker`, `UrlLoadWorker`, `DetailSummaryWorker`, `DetailBatchWorker`, `AllRoomsDetailWorker`, `AllRoomsUrlSyncWorker`, `BackupWorker`, `RecoveryWorker`)는 각각 독립적인 `Database()` 인스턴스 또는 파일 I/O를 사용
- 싱글톤 `get_db()`를 워커와 공유하지 않음 (SQLite 동시 접근 충돌 방지)
- 작업 완료 후 `engine.dispose()`로 명시적 연결 해제 (DB를 쓰는 워커)

---

## 5. CLI 도구 (제거됨, v2.9.0)

`src/manual/` CLI 스크립트와 기본 마크다운 요약 파이프라인은 **v2.9.0에서 제거**되었습니다. 모든 요약은 GUI의 상세 분석 HTML로만 생성합니다.
