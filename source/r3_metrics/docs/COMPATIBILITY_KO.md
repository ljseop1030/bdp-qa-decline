# 호환성

대상은 Python 2.7.8 / Spark 1.3.0 / CDH 5.4.3 / Java 7입니다. 기존 v0.1의 SQLContext, 명시 스키마, 연도별 고유 임시 테이블, 구형 CAST 대응을 유지합니다. 130사이트 확장은 표준 라이브러리만 추가 사용합니다.

Python 3 호스트 테스트는 수업 VM의 Python 2.7 및 실제 Spark/Hive 실행을 대체하지 않습니다. 검증 현황은 VALIDATION_KO.md를 따릅니다.

현재 category/size-matched 입력은 R1 v0.4-rc1이며, 과거 legacy130만 v0.3을 유지합니다. 프로필의 버전을 실행 전후 status 검사와 Spark 사이트 작업에 전달합니다.

Spark SQL shuffle 파티션은 16개, 실행기와 VM 종합 시험의 driver 메모리 기본값은 1024m입니다. 두 설정은 24사이트 VM 검증에서 사용한 값입니다. 지표 계산과 원본 스키마는 변경하지 않습니다. 최신 실행법과 실제 VM 재현 범위는 [README](../README.md)에 기록합니다.
