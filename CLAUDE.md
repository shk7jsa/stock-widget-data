# Project instructions

## 발표자료 (presentations)

발표자료·슬라이드·프레젠테이션·덱을 만들어 달라는 요청은 항상
`.claude/skills/cinematic-presentation` 스킬(`/cinematic-presentation`)을 기반으로 만든다.

- 출처: https://github.com/KeyboardMaestro/cinematic-presentation-skill (v1.3.0, 커밋은 `UPSTREAM_COMMIT` 참고)
- `SKILL.md`와 `references/`의 절차(intake → plan → build_talk.py → npm run build → audit_deck.py)를 따른다.
- 결과물은 저장소 루트의 새 폴더(`presentation/`, `presentation-2/` …)에 만든다.
- 사용자가 PPTX 등 다른 형식을 명시한 경우에만 다른 방식을 쓴다.

## 발표자료 보관과 검증

- 이 저장소는 공개되어 있다. 발표 결과물은 기본적으로 로컬에만 보관한다. 원본 자료와 제작 계획은 저장소 밖에 둔다. 사용자가 명시적으로 요청하지 않는 한 발표 파일을 커밋하거나 게시하지 않는다.
- 노트와 출처는 HTML에 들어가며 노트를 열면 청중도 볼 수 있다. 공유 전에 민감한 정보와 비공개 링크를 제거한다.
- 기존 발표를 고칠 때는 원본을 보존한다. 새 폴더에 다시 생성할 경우 대본, 출처, 시간과 직접 수정한 화면을 원본과 비교한다.
- 스킬 수정 후 스킬 디렉터리에서 `python3 -m unittest discover -s tests`를 실행한다. 생성물에서 `npm ci`, `npm run build`와 브라우저 확인을 각각 수행하고 생략한 검증은 명시한다.
