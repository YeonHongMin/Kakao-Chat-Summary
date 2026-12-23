# 04. Data Design

## 1. 데이터 저장 전략

이 프로젝트는 **이중 저장** 전략을 사용합니다:
1. **SQLite 데이터베이스**: 빠른 조회 및 통계
2. **파일 저장소**: 백업 및 복구용 Markdown 파일

---

## 2. SQLite 데이터베이스

### 2.1 데이터베이스 파일
```
data/db/chat_history.db
```

### 2.2 테이블 스키마

#### chat_rooms (채팅방)
| 컬럼 | 타입 | 설명 |
|------|------|------|
| id | INTEGER | Primary Key |
| name | VARCHAR(255) | 채팅방 이름 |
| file_path | VARCHAR(512) | 원본 파일 경로 |
| participant_count | INTEGER | 참여자 수 (기본: 0) |
| last_sync_at | DATETIME | 마지막 동기화 시각 |
| created_at | DATETIME | 생성일 |

#### messages (메시지)
| 컬럼 | 타입 | 설명 |
|------|------|------|
| id | INTEGER | Primary Key |
| room_id | INTEGER | FK → chat_rooms.id |
| sender | VARCHAR(255) | 발신자 |
| content | TEXT | 메시지 내용 |
| message_date | DATE | 메시지 날짜 |
| message_time | TIME | 메시지 시간 |
| raw_line | TEXT | 원본 라인 |
| created_at | DATETIME | 생성일 |

**UniqueConstraint**: (room_id, sender, message_date, message_time, content)

#### summaries (요약)
| 컬럼 | 타입 | 설명 |
|------|------|------|
| id | INTEGER | Primary Key |
| room_id | INTEGER | FK → chat_rooms.id |
| summary_date | DATE | 요약 대상 날짜 |
| summary_type | VARCHAR(50) | 요약 타입 (daily/2days/weekly) |
| content | TEXT | 요약 내용 |
| llm_provider | VARCHAR(100) | 사용된 LLM |
| token_count | INTEGER | 토큰 수 |
| created_at | DATETIME | 생성일 |

#### urls (추출된 URL)
| 컬럼 | 타입 | 설명 |
|------|------|------|
| id | INTEGER | Primary Key |
| room_id | INTEGER | FK → chat_rooms.id |
| url | TEXT | URL (정규화됨) |
| descriptions | TEXT | 설명 목록 (" / " 구분) |
| source_date | DATE | 출처 날짜 |
| created_at | DATETIME | 생성일 |
| updated_at | DATETIME | 수정일 |

**UniqueConstraint**: (room_id, url)

#### sync_logs (동기화 로그)
| 컬럼 | 타입 | 설명 |
|------|------|------|
| id | INTEGER | Primary Key |
| room_id | INTEGER | FK → chat_rooms.id |
| status | VARCHAR(50) | 상태 (success/failed/partial) |
| message_count | INTEGER | 메시지 수 |
| new_message_count | INTEGER | 신규 메시지 수 |
| error_message | TEXT | 에러 메시지 |
| synced_at | DATETIME | 동기화 시각 |

---

## 3. 파일 저장소 구조

### 3.1 디렉터리 구조 (v2.9.26 기준)
```
data/
├── db/                          # SQLite 데이터베이스
│   └── chat_history.db
├── original/                    # 원본 대화 (파싱된 결과)
│   ├── .gitkeep
│   └── <채팅방명>/
│       ├── <채팅방명>_20261220_full.md
│       └── ...
├── detail_summary/              # LLM 상세 분석 HTML 결과 (v2.9.0+ 주 저장소)
│   └── <채팅방명>/
│       ├── <채팅방명>_20261220_detail.html
│       └── ...
├── summary/                     # 레거시 마크다운 요약 (v2.9.0 이후 보존 전용)
│   └── <채팅방명>/
│       └── <채팅방명>_20240120_summary.md
├── url/                         # URL 추출 결과
│   └── <채팅방명>/
│       ├── <채팅방명>_urls_recent.md     # 최근 3일
│       ├── <채팅방명>_urls_weekly.md     # 최근 1주
│       └── <채팅방명>_urls_all.md        # 전체
└── backup/                      # 전체 및 채팅방 백업 스냅샷 (v2.9.26 아카이브 고속 백업)
    ├── <YYYYMMDD_HHMMSS>/                # 전체 백업: db/chat_history.db + files_archive.zip
    └── <YYYYMMDD_HHMMSS>_<채팅방명>/     # 개별 방 백업: files_archive.zip (레거시 폴더 백업도 복원 호환)

upload/                          # 카카오톡 대화 내보내기 파일 업로드 기본 폴더 (일괄 업로드 자동 매칭 대상)
```

### 3.2 파일 명명 규칙

| 파일 유형 | 형식 | 예시 |
|-----------|------|------|
| 원본 대화 | `<채팅방>_YYYYMMDD_full.md` | `개발팀_20261220_full.md` |
| 상세 분석 HTML | `<채팅방>_YYYYMMDD_detail.html` | `개발팀_20261220_detail.html` |
| 요약 (레거시) | `<채팅방>_YYYYMMDD_summary.md` | `개발팀_20240120_summary.md` |
| URL (최근3일) | `<채팅방>_urls_recent.md` | `개발팀_urls_recent.md` |
| URL (최근1주) | `<채팅방>_urls_weekly.md` | `개발팀_urls_weekly.md` |
| URL (전체) | `<채팅방>_urls_all.md` | `개발팀_urls_all.md` |
| 백업 아카이브 | `files_archive.zip` | `data/backup/20261224_012000/files_archive.zip` |

---

## 4. 입력 데이터 형식

### 4.1 카카오톡 내보내기 파일 (.txt)

**PC/Mac 형식**:
```
[채팅방 이름] 카카오톡 대화
저장한 날짜 : 2024-01-24 15:00:00

--------------- 2024년 1월 20일 토요일 ---------------
[홍길동] [오전 10:00] 안녕하세요
[김철수] [오전 10:01] 네, 안녕하세요!
[홍길동] [오전 10:02] 오늘 회의 시간이 어떻게 되나요?

--------------- 2024년 1월 21일 일요일 ---------------
[홍길동] [오후 2:00] 회의록 공유드립니다
[홍길동] [오후 2:00] https://notion.so/meeting-notes
```

**모바일 형식**:
```
2024년 1월 20일 토요일
홍길동 : 안녕하세요
김철수 : 네, 안녕하세요!
```

---

## 5. 내부 데이터 구조

### 5.1 ParseResult (parser.py)

```python
@dataclass
class ParseResult:
    messages_by_date: Dict[str, List[str]]
    # 예시:
    # {
    #     "2024-01-20": [
    #         "[홍길동] [오전 10:00] 안녕하세요",
    #         "[김철수] [오전 10:01] 네, 안녕하세요!"
    #     ],
    #     "2024-01-21": [
    #         "[홍길동] [오후 2:00] 회의록 공유드립니다"
    #     ]
    # }
    
    total_dates: int
    # 예시: 2
```

### 5.2 상세 분석 LLM API 응답 구조 (`detail_prompt.call_detail_llm`, v2.9.24+)

**성공 시**:
```python
{
    "success": True,
    "content": "<!DOCTYPE html><html>...</html>",  # 다크 테마 래핑 및 후처리·원본 URL 100% 보강 완료 HTML
    "usage": {
        "prompt_tokens": 12889,
        "completion_tokens": 21798,
        "total_tokens": 34687
    }
}
```

**실패 시**:
```python
{
    "success": False,
    "error": "API Error 401: Unauthorized"
}
```

### 5.3 URL 추출 결과 (url_extractor.py)

```python
# Dict[str, List[str]]
{
    "https://fastapi.tiangolo.com": ["FastAPI 공식 문서"],
    "https://github.com/example": ["프로젝트 레포", "소스코드 저장소"],
    "https://notion.so/wiki": []  # 설명 없음
}
```

---

## 6. 파일 포맷

### 6.1 원본 대화 파일 (*_full.md)

```markdown
# 개발팀 - 2024-01-20 대화 원본

> 총 42개 메시지

---

[홍길동] [오전 10:00] 안녕하세요
[김철수] [오전 10:01] 네, 안녕하세요!
[홍길동] [오전 10:02] 오늘 회의 시간이 어떻게 되나요?
...
```

### 6.2 요약 파일 (*_summary.md)

```markdown
# 개발팀 - 2024-01-20 요약

> LLM: Z.AI GLM | 생성: 2024-01-25 15:30:00

---

### 🌟 3줄 요약
1. 새 프로젝트 킥오프 미팅 진행
2. 기술 스택 논의 (Python, FastAPI)
3. 다음 주 스프린트 계획 수립

### ❓ Q&A 및 해결된 문제
- Q: FastAPI vs Django?
- A: 빠른 개발에는 FastAPI 권장

### 💬 주요 토픽 & 논의
- 프로젝트 일정 협의
- 역할 분담 논의

### 💡 꿀팁 및 도구 추천
- FastAPI 공식 문서 참고
- VS Code 추천 확장 공유

### 🔗 링크/URL
- https://fastapi.tiangolo.com (FastAPI 공식)
- https://github.com/example/project (레포)

### 📅 일정 및 공지
- 다음 회의: 1/22(월) 14:00
```

### 6.3 URL 목록 파일 (*_urls_*.md)

```markdown
# 🔗 [개발팀] URL 목록 (전체)

> 총 415개 URL | 생성: 2024-01-25 15:30:00

---

#1 https://fastapi.tiangolo.com
    : FastAPI 공식 문서

#2 https://github.com/example/project
    : 프로젝트 레포 / 소스코드 저장소

#3 https://notion.so/wiki/guide
    : 설명 없음
...
```

---

## 7. 데이터 복구 메커니즘

### 7.1 복구 흐름

```
data/original/ 스캔
       │
       ▼
채팅방별 디렉터리 탐색
       │
       ▼
각 *_full.md 파일 파싱
       │
       ▼
DB에 채팅방 생성/갱신
       │
       ▼
메시지 추출 → DB 저장
       │
       ▼
data/summary/ 스캔
       │
       ▼
각 *_summary.md 파일 로드
       │
       ▼
DB에 요약 저장
```

### 7.2 파일-DB 동기화 규칙 (v2.9.26 업데이트)

1. **원본 파일이 진실의 원천**: 파일 내용이 DB와 다르면 파일 우선
2. **메시지 내용 MD5 해시 기반 요약 무효화 (v2.5.1 / v2.9.22)**: `save_daily_original_with_stats()`가 기존 파일을 1회만 읽어 병합 전/후 메시지 본문 MD5 해시와 메시지 증가분(10개 이상)을 비교해 실제 변경된 날짜만 상세 분석 HTML을 무효화하고, 변경 없는 날짜는 NFS 덮어쓰기를 생략
3. **데이터 감소 방지 (Safety Check)**: 병합 결과가 기존 메시지 수보다 적으면 덮어쓰지 않음 (Data Loss 방지)
4. **요약 백업 정책**: 상세 분석 무효화 시 기존 `.html` 파일을 `.bak`로 백업 (영구 삭제 방지)
5. **벌크 중복 방지 DB 저장 (v2.9.22)**: 대상 날짜 범위 1회 `SELECT` + 메모리 `set` 필터링(`NULL` 포함 정합성 보장) + SQLite 벌크 `INSERT OR IGNORE` 단일 트랜잭션
6. **원본 URL 100% 무손실 보강 (v2.9.24)**: 상세 분석 생성 시와 URL 병렬 동기화 시 모두 원본 `_full.md`를 함께 대조해 누락된 공유 URL을 자동 복구
