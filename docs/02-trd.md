# 02. Technical Requirements Document (TRD)

## 1. 시스템 아키텍처 (v2.9.26)

```
┌─────────────────────────────────────────────────────────────────────┐
│                        app.py (메인 진입점)                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                  ui/main_window.py                           │   │
│  │                   (PySide6 GUI)                              │   │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │   │
│  │  │ 대시보드 │  │날짜별요약│  │ URL 정보 │  │ 🔧 기타  │    │   │
│  │  └──────────┘  └──────────┘  └──────────┘  └──────────┘    │   │
│  │  HBox 레이아웃 상태바 (v2.9.2: 좌/중앙/우) │               │   │
│  └──────────────────────────┬──────────────────────────────────┘   │
│                             │                                       │
│  ┌──────────────────────────┼──────────────────────────────────┐   │
│  │              비즈니스 로직 & 데이터 처리                    │   │
│  │  ┌─────────┐  ┌────────────┐  ┌──────────────┐  ┌────────┐ │   │
│  │  │parser.py│  │detail_prompt│  │file_storage.py│ │url_extr│ │   │
│  │  │(파싱)   │  │.py (상세분석)│  │(파일 저장소)  │ │actor  │ │   │
│  │  └────┬────┘  └─────┬──────┘  └──────┬───────┘  └───┬────┘ │   │
│  │       │             │                │               │       │   │
│  │       │      ┌──────┴──────┐        │               │       │   │
│  │       │      │full_config.py│       │               │       │   │
│  │       │      │(다중 LLM API)│       │               │       │   │
│  │       │      └──────┬──────┘        │               │       │   │
│  │       │             │                │               │       │   │
│  │       └─────────────┼────────────────┼───────────────┘       │   │
│  │                     │                │                       │   │
│  │           ┌─────────┴─────────┐  ┌──┴────────────┐           │   │
│  │           │   db/database.py  │  │  (SQLite)    │           │   │
│  │           │  (SQLAlchemy ORM) │  │  chat_history│           │   │
│  │           └───────────────────┘  │     .db      │           │   │
│  │                                   └──────────────┘           │   │
│  └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 2. 모듈 상세

### 2.1 app.py
**역할**: 애플리케이션 진입점

```python
# PySide6 애플리케이션 초기화
app = QApplication(sys.argv)
window = MainWindow()
window.show()
sys.exit(app.exec())
```

---

### 2.2 ui/main_window.py
**역할**: 메인 GUI 윈도우

**주요 클래스** (v2.9.26 기준):
| 클래스 | 설명 |
|--------|------|
| `MainWindow` | 메인 윈도우 (탭, 메뉴, 상태바). 기동 시 `_load_rooms()` 및 `_check_initial_env_setup()`(v2.9.23) QTimer 지연 |
| `ElidedLabel` | 가용 너비 초과 시 말줄임(`…`) 처리 및 전체 텍스트 툴팁 제공 QLabel (상태바·경로 표시, v2.9.25) |
| `CenterAlignComboBoxStyle` | 콤보박스 버튼/드롭다운 텍스트 가운데 정렬 QProxyStyle (v2.9.14) |
| `FileUploadWorker` | 파일 업로드 백그라운드 처리 (`done` 시그널 분리, 범위 1회 벌크 DB 저장, v2.9.22) |
| `RoomListLoadWorker` | 채팅방 목록 + 메시지 수 비동기 로드 (대용량 DB 프리징 방지, % 진행률, v2.9.14) |
| `UrlLoadWorker` | URL 탭 DB·파일 로드 (UI 스레드 비블로킹, v2.9.10) |
| `RoomStatsWorker` | 채팅방 통계 비동기 조회 — 방 전환 시 대용량 집계의 UI 블로킹 방지, `_room_cache` 저장 (v2.9.20) |
| `DateTabLoadWorker` | 날짜 탭 데이터 비동기 로드 — 날짜 glob + 원본/상세 파일 읽기 (v2.9.20) |
| `RoomRefreshWorker` | 단일 채팅방 재조회 — 업로드 완료 후 메시지 수·정보 백그라운드 갱신 (v2.9.21) |
| `DetailSummaryWorker` | 단일 날짜 상세 분석 생성 (QThread, `cancel_event` 지원) |
| `DetailBatchWorker` | 다중 날짜 상세 분석 일괄 생성 (QThread, `cancel_event` 지원) |
| `AllRoomsDetailWorker` | 전체 채팅방 상세 분석 일괄 생성 (순차, 레거시 — QThread, `cancel_event` 지원, 요약 순서 정렬 v2.9.14) |
| `AllRoomsScanWorker` | 전체 채팅방 상세 분석 다이얼로그 오픈 전 방별 미완료 날짜 32스레드 병렬 `os.scandir` 비동기 집계 (UI 프리징 제거 + 상태바 `기동 중` 진행률 표시, v2.9.26) |
| `ParallelAllRoomsDetailWorker` | 전체 채팅방 상세 분석 병렬 생성 (레인 1~4 기본 4, 다중 LLM 라운드로빈, 제공자별 동시 4건 세마포어, `precomputed_dates`로 재스캔 생략, 코디네이터 단독 DB 쓰기, v2.9.16/v2.9.25/v2.9.26) |
| `AllRoomsUrlSyncWorker` | 전체 채팅방 URL 동기화 (QThread, 멀티스레드 병렬 HTML+원본 `_full.md` 보강 파싱 v2.9.15/v2.9.24) |
| `BackupWorker` | 전체/채팅방 고속 아카이브 백업 (`files_archive.zip`, 진행률·즉시 취소, v2.9.11/v2.9.26) |
| `RecoveryWorker` | DB 복구 백그라운드 처리 |
| `CreateRoomDialog` | 채팅방 생성 다이얼로그 |
| `UploadFileDialog` | 개별 파일 업로드 다이얼로그 |
| `BatchUploadDialog` | 전체 채팅방 일괄 파일 업로드 다이얼로그 (`upload/` 최신 파일 한글 자모 유사도 1:1 자동 매칭 + 개별 수정, `Ctrl+Shift+O`, v2.9.26) |
| `DetailSummaryOptionsDialog` | 상세 분석 옵션 다이얼로그 (Ctrl+G) |
| `SummaryProgressDialog` | 요약 진행률 다이얼로그 (레거시, 보존) |
| `SummaryProgressWidget` | 상태바 내장 비모달 프로그레스 위젯 (`ElidedLabel` 적용, v2.9.2/v2.9.25) |
| `DashboardCard` | 대시보드 통계 카드 (컴팩트, update_card 메서드) |
| `SettingsDialog` | 설정 다이얼로그 (LLM 제공자·API 키 → `.env.local` 영구 저장) |

**탭 구조**:
1. **📊 대시보드**: 채팅방 통계
2. **📅 날짜별 상세 분석**: 달력, 상세 분석 HTML 보기/생성
3. **🔗 URL 정보**: 공유된 URL 목록 (섹션당 화면 50개), 동기화/복구 버튼
4. **🔧 기타**: 통계 갱신, 채팅방 백업/복원

---

### 2.3 db/database.py
**역할**: SQLite 데이터베이스 관리

**클래스**: `Database`

**주요 메서드**:
| 메서드 | 설명 |
|--------|------|
| `create_room(name, file_path=None)` | 채팅방 생성 |
| `get_all_rooms()` | 채팅방 목록 (메시지 수 내림차순) |
| `get_all_rooms_with_message_counts()` | 채팅방 + 메시지 수 단일 쿼리 (기동 N+1 방지, v2.9.10) |
| `get_room_by_id(room_id)` | 채팅방 조회 |
| `get_room_by_name(name)` | 이름으로 채팅방 조회 |
| `get_room_stats(room_id)` | 채팅방 통계 조회 (COUNT/DISTINCT/MIN/MAX 단일 집계 쿼리, v2.9.20) |
| `delete_room(room_id)` | 채팅방 삭제 |
| `add_messages(room_id, messages, batch_size=5000)` | 메시지 일괄 추가 (날짜 범위 1회 `SELECT` + 메모리 중복 필터링 + SQLite 벌크 `INSERT OR IGNORE` 단일 트랜잭션, v2.9.22) |
| `get_messages_by_room(room_id, start_date, end_date)` | 메시지 조회 |
| `get_message_count_by_date(room_id, target_date)` | 날짜별 메시지 수 |
| `add_summary(room_id, summary_date, summary_type, content, llm_provider)` | 요약 저장 |
| `get_summaries_by_room(room_id, summary_type)` | 요약 목록 조회 |
| `delete_summary(room_id, summary_date)` | 요약 삭제 |
| `add_urls_batch(room_id, urls)` | URL 일괄 추가 (단일 세션·트랜잭션 벌크 저장, v2.9.15) |
| `get_urls_by_room(room_id)` | URL 목록 조회 |
| `clear_urls_by_room(room_id)` | URL 전체 삭제 |

**SQLite 최적화**:
- 저널 모드: 로컬 디스크 WAL / 네트워크(NFS·SMB) 경로 감지 시 DELETE (v2.9.13)
- `synchronous=NORMAL` + `busy_timeout=30000` (NFS 락 대기 완화, v2.9.14)
- `Base.metadata.create_all`은 프로세스·DB 경로별 1회만 실행 — 워커용 `Database()` 생성마다 NFS DDL 반복 방지 (v2.9.20)
- `expire_on_commit=False` (세션 종료 후 ORM 객체 속성 접근 허용)
- 배치 처리 (500개 단위)
- 중복 메시지 체크

---

### 2.4 db/models.py
**역할**: SQLAlchemy ORM 모델 정의

| 모델 | 테이블 | 설명 |
|------|--------|------|
| `ChatRoom` | `chat_rooms` | 채팅방 정보 |
| `Message` | `messages` | 메시지 (UniqueConstraint) |
| `Summary` | `summaries` | 날짜별 요약 |
| `URL` | `urls` | 추출된 URL (UniqueConstraint: room_id, url) |
| `SyncLog` | `sync_logs` | 동기화 로그 |

---

### 2.5 file_storage.py
**역할**: 파일 기반 데이터 저장 (백업/복구용)

**주요 메서드**:
| 메서드 | 설명 |
|--------|------|
| `save_daily_original(room, date, messages)` | 원본 대화 저장 |
| `save_daily_original_with_stats(room, date, messages)` | 원본 대화 병합 저장 + 변경 전/후 MD5 해시·메시지 수 1회 읽기로 반환 (NFS 반복 읽기 제거, v2.9.22) |
| `save_detail_summary(room, date, html_content)` | 상세 분석 HTML 저장 (`data/detail_summary/`) |
| `load_daily_original(room, date)` | 원본 대화 로드 |
| `load_detail_summary(room, date)` | 상세 분석 HTML 로드 |
| `get_available_dates(room)` | 원본 존재 날짜 목록 |
| `get_summarized_dates(room)` | 상세 분석 완료 날짜 목록 |
| `get_dates_needing_summary(room)` | 상세 분석 필요 날짜 (신규/업데이트) |
| `invalidate_summary_if_content_changed(room, date, old_hash, new_hash, ...)` | MD5 메시지 해시 변경 시 상세 분석 HTML `.bak` 백업 무효화 (v2.5.1/v2.8.1) |
| `get_all_rooms()` | 모든 채팅방 목록 (디렉터리 스캔) |
| `create_full_backup(progress_callback=None, cancel_check=None)` | 전체 백업 (`os.scandir` 16스레드 스캔 + DB 4MB 스트림 복사 + 24스레드 병렬 읽기 → 단일 `files_archive.zip` 저장, v2.9.26) |
| `get_backup_list(calculate_size=False)` | 백업 목록 조회 (기본 크기 계산 생략 — NFS 지연 방지, v2.9.14) |
| `backup_room(room, progress_callback=None, cancel_check=None)` | 개별 채팅방 백업 (단일 `files_archive.zip` 고속 백업, v2.9.26) |
| `get_rooms_in_backup(backup_path)` | 백업 내 채팅방 목록 (`files_archive.zip` 및 레거시 폴더 백업 모두 지원, v2.9.26) |
| `restore_from_backup(backup_path, room=None)` | 백업에서 복원 (`files_archive.zip` 및 레거시 폴더 백업 100% 호환, 전체 복원 시 WAL/SHM 세트 교체, v2.9.26) |

---

### 2.6 full_config.py
**역할**: 전역 설정 및 다중 LLM 제공자 관리

**LLM 제공자 설정 (`LLMProvider.max_concurrency = 4`)**:
| Provider | API URL | Model | 환경변수 |
|----------|---------|-------|----------|
| glm | .../api/coding/paas/v4/chat/completions | glm-5.2 | ZAI_API_KEY (1M ctx) |
| chatgpt | .../v1/chat/completions | gpt-4o-mini | OPENAI_API_KEY |
| minimax | .../v1/chat/completions | MiniMax-M3 (**기본**) | MINIMAX_API_KEY (출력 131K, `reasoning_effort="low"`) |
| deepseek | .../v1/chat/completions | deepseek-v4-flash | DEEPSEEK_API_KEY (1M ctx, 출력 131K) |
| commandcode | api.commandcode.ai/provider/v1/chat/completions | deepseek/deepseek-v4.1-flash | COMMANDCODE_API_KEY (1M ctx, 출력 131K, v2.9.24) |
| opencode-go | opencode.ai/inference/go/openai/v1/chat/completions | deepseek-v4.1-flash | OPENCODE_API_KEY (1M ctx, 출력 131K, `x-opencode-session`, v2.9.26) |
| perplexity | .../chat/completions | sonar | PERPLEXITY_API_KEY |
| grok | .../v1/chat/completions | grok-4-1-fast-non-reasoning | XAI_API_KEY |
| qwen-or | openrouter.ai | (OPENROUTER_MODEL) | OPENROUTER_API_KEY |
| qwen-kilo | kilo.ai gateway | (KILO_MODEL) | KILO_API_KEY |
| mimo | token-plan-sgp.xiaomimimo.com (tp-) / api.xiaomimimo.com (sk-) | mimo-v2.5-pro | MIMO_API_KEY (1M ctx) |
| ollama | (OLLAMA_BASE_URL) | (OLLAMA_MODEL) | (없음) |

**Config 주요 메서드** (v2.9.8 / v2.9.23):
- `has_any_api_key()` — 유효한 클라우드 LLM API 키가 1개 이상 설정되었는지 확인 (초기 설정 온보딩용, v2.9.23)
- `save_provider_to_env(provider)` — `LLM_PROVIDER`를 `.env.local`에 저장
- `save_api_key_to_env(api_key, provider)` — API 키 저장 (빈 값이면 파일 미갱신)
- `_input_chars_from_context(context_tokens, reserved_output_tokens)` — 입력 chars 상한 계산

**입력 컨텍스트 기본값** (`(context − max_tokens) × 1.5` chars):

| Provider | Context | max_tokens | max_input_chars |
|----------|---------|------------|-----------------|
| glm | 1M | 32768 | 1450848 |
| chatgpt | 128K | 16384 | 167424 |
| minimax | 512K | 131072 | 571392 |
| deepseek / commandcode / opencode-go | 1M | 131072 | 1303392 |
| perplexity | 128K | 16000 | 168000 |
| mimo | 1M | 32768 | 1450848 |
| grok / qwen-or / qwen-kilo / ollama | 2M / — | — | 0 (무제한) |

**환경 변수 로드**:
- `.env.local` (우선순위 높음)
- `.env`

---

### 2.7 llm_client.py (제거됨, v2.9.0)
기본 마크다운 요약 클라이언트는 삭제되었습니다. LLM 호출은 `detail_prompt.call_detail_llm()`이 담당합니다 (`cancel_event` 지원, v2.9.10).

---

### 2.8 parser.py
**역할**: 카카오톡 텍스트 파일 파싱

**클래스**: `KakaoLogParser`

**지원 형식**:
```
# PC/Mac: --------------- 2024년 1월 24일 ---------------
# 모바일: 2024년 1월 24일 수요일
# 심플: 2024. 1. 24.
```

---

### 2.9 chat_processor.py (제거됨, v2.9.0)
기본 마크다운 요약 처리기는 삭제되었습니다. 상세 분석 응답 후처리는 `detail_prompt.py`가 담당합니다.

| 함수 | 설명 |
|------|------|
| `generate_detail_prompt` | 같은 주제만 묶는 토픽 규칙 + 본문 `<li>` 링크 필수 규칙이 포함된 프롬프트 생성 (v2.9.17) |
| `sanitize_heading_tags` | `<h2>...</h>`, `</hp>`, 미닫힘 `<h1~6>` 태그 자동 정규화 (`QTextBrowser` 큰 글씨 번짐 방지, v2.9.24) |
| `auto_link_topics_in_html` | URL 카드/원본 대화의 레포명·도메인 키워드로 본문 `<li>`에 누락된 🔗 보정 (v2.9.17) |
| `ensure_all_raw_urls_in_html` | 원본 대화(`_full.md`)의 모든 URL을 전수 대조하여 LLM 출력에서 누락된 URL 카드를 100% 자동 보충 (v2.9.24) |
| `call_detail_llm` | LLM 호출 (`x-opencode-session` 지원, `finish_reason=="length"` 최대 3회 자동 이어쓰기, `>240K chars` 시간순 분할 요약·병합, 후처리 및 검증, v2.9.24/v2.9.26) |
| `wrap_detail_html` | 다크 테마 HTML 래핑 |

---

### 2.10 import_to_db.py
**역할**: CLI 기반 대량 DB import 유틸

**클래스**:
| 클래스 | 설명 |
|--------|------|
| `MessageParser` | 메시지 라인 파싱 (닉네임, 시간, 내용 추출) |
| `DataImporter` | 파일/디렉터리 일괄 import, 통계 표시 |

```bash
python src/import_to_db.py <파일 또는 디렉터리> [--stats] [--daily]
```

---

### 2.11 url_extractor.py
**역할**: URL 추출, 정규화 및 저장

| 함수 | 설명 |
|------|------|
| `extract_urls_from_text(text)` | 텍스트에서 URL 추출 |
| `extract_urls_from_html(html_text)` | 상세 분석 HTML의 `url-card`·`<a href>`에서 URL+설명 추출 (v2.9.0) |
| `extract_urls_from_original_text(text)` | 원본 대화(`_full.md`)에서 공유 URL + 주변 발화 문맥 추출 (v2.9.24) |
| `extract_room_urls_parallel(storage, room, max_workers=10, ...)` | 채팅방 상세 HTML + 원본 `_full.md`를 `ThreadPoolExecutor`로 병렬 로드·추출하여 URL 누락 0% 보장 (v2.9.15/v2.9.24) |
| `merge_urls_by_date(urls_by_date, start_date=None)` | 동일 URL은 최신 날짜 설명만 유지 (v2.9.9) |
| `extract_url_with_description(line)` | 단일 라인에서 URL+설명 추출 |
| `normalize_url(url)` | URL 정규화 (특수문자, fragment 제거) |
| `deduplicate_urls(urls_dict)` | URL 중복 제거 및 설명 병합 |
| `save_urls_to_file(dict, path)` | URL 목록 파일 저장 |

---

## 3. 데이터 흐름

### 3.1 파일 업로드 흐름
```
[파일 선택] → [FileUploadWorker]
       │
       ▼
[KakaoLogParser] → 날짜별 메시지 그룹화
       │
       ▼
[Database.add_messages] → SQLite 저장 (중복 체크)
       │
       ▼
[FileStorage.save_daily_original] → Markdown 파일 저장
       │
       ▼
[기존 요약 무효화] → 메시지 증가 시 요약 삭제
```

### 3.2 상세 분석 생성 흐름
```
[상세 분석 옵션 선택] → [DetailSummaryWorker / DetailBatchWorker / ParallelAllRoomsDetailWorker]
       │
       ▼
[FileStorage.get_dates_needing_summary] → 상세 분석 필요 날짜 확인
       │
       ▼
[FileStorage.load_daily_original] → 원본 대화 로드
       │
       ▼
[call_detail_llm] → LLM API 호출 (cancel_event로 즉시 취소 가능)
       │
       ▼
[후처리] strip_reasoning → clean_foreign_chars → auto_link_topics_in_html (v2.9.17)
       │
       ▼
[응답 검증 + wrap_detail_html] → HTML 래핑
       │
       ▼
[FileStorage.save_detail_summary] → data/detail_summary/ 저장
```

### 3.2.1 병렬 상세 분석 흐름 (v2.9.16 / v2.9.25)
```
[Ctrl+Shift+G: 모델 복수 체크 + 레인 수 선택(기본 4)] → [ParallelAllRoomsDetailWorker (코디네이터)]
       │
       ├─ 레인 1~4 (ThreadPoolExecutor): 방 단위 병렬
       │    └─ LLM 호출 (제공자별 세마포어, 동시 4건 상한) → HTML 파일 저장만
       │
       └─ 코디네이터 (단독 DB 쓰기자):
            방 완료 이벤트 수신 → 방별 URL 동기화 (clear_urls_by_room → add_urls_batch, 직렬)
```

### 3.3 백업 흐름 (v2.9.11 / v2.9.26)
```
[전체 백업 / 채팅방 백업] → [_busy_guard]
       │
       ▼
[BackupWorker] → os.scandir 16스레드 스캔 → DB 4MB 스트림 복사 + 24스레드 병렬 읽기 → 단일 files_archive.zip 스트리밍 저장
       │
       ▼
[취소 시] 단일 아카이브 파일 즉시 정리 (<0.1초)  /  [완료] data/backup/<timestamp>/
```

### 3.4 CLI 스크립트 (제거됨, v2.9.0)
`src/manual/` CLI와 `chat_processor`/`llm_client` 기반 마크다운 요약은 더 이상 제공되지 않습니다.

---

## 4. 에러 처리

| 에러 유형 | 처리 방식 |
|-----------|-----------|
| 파일 없음 | 경고 다이얼로그 |
| `.env.local` / API 키 없음 | 기동 차단 없이 정상 실행 후 `[⚙️ 지금 설정하기]` 팝업으로 `SettingsDialog` 즉시 연동 (v2.9.23) |
| API 타임아웃 / 출력 잘림 | `finish_reason=="length"` 시 최대 3회 자동 이어쓰기(Continuation), 타임아웃 시 재시도 및 로그 기록 (v2.9.24) |
| 불완전 LLM 응답 | 저장 거부, 경고 메시지 |
| DB 손상 | 복구 기능 제공 |

---

## 5. 로깅 시스템

**로그 파일**: `logs/summarizer_YYYYMMDD.log`

| 레벨 | 출력 대상 | 용도 |
|------|-----------|------|
| DEBUG | 파일만 | API 요청/응답 상세 정보 |
| INFO | 파일만 | 처리 진행 상황 |
| WARNING | 파일 + 콘솔 | 경고 메시지 |
| ERROR | 파일 + 콘솔 | 에러 상세 |
