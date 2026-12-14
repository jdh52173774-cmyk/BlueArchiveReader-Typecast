# v1.2.0 검증 기록

- Windows x64 / Python 3.10.6 / PyInstaller 6.22.3에서 빌드.
- 전체 단위·통합 테스트 122개 실행, 실패 없음, 로컬 미배포 캡처 테스트 1개 건너뜀.
- UI smoke: 마스킹 API 입력, OCR 준비, 음량 조절, 긴 대사 선택·복사 상태 확인.
- EXE `--self-test-report`: 버전, 한국어 OCR, 의존성, 213명 연결, 보이스 튜닝 확인.
- EXE 자체 검사에서 `이부기 → 이부키`, `제리노 → 체리노` 확인.
- PyInstaller 내부 모듈 목록 검사: PaddleOCR/numpy/cv2/테스트 제외.
- 개인 설정·환경 파일·게임 캡처·사용자 TTF 미포함 확인.
  pygame의 배포용 기본 글꼴 `freesansbold.ttf`는 의존성으로 포함됨.
- 소스 파일 대상 자격 증명 패턴 및 개인 파일 경로 검사 통과.
- ZIP은 EXE·배포 사용 안내·패치 노트 3개 파일만 포함.
- ZIP 무결성 및 압축 내부 EXE SHA-256 일치 확인.
- EXE와 ZIP의 SHA-256을 `SHA256SUMS.txt`로 제공.
- 검사 중 실제 Typecast 합성·사용자 API 키 사용 없음.

실제 유료 API 합성, 모든 계정별 보이스 권한, 한국어 OCR 미설치 PC의
UAC/Windows 기능 다운로드, 모든 게임 화면의 정확도는 검증하지 않았습니다.
