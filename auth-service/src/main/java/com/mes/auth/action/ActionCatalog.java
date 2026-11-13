package com.mes.auth.action;

import java.util.List;
import java.util.Map;

/** 조치 등록의 선택지 목록 (5M1E). 단일 출처 — 프론트는
 *  GET /api/actions/meta 로 받아 쓴다 (PHASE9_ACTION_DESIGN.md §2). */
public final class ActionCatalog {

    private ActionCatalog() {
    }

    public record Option(String code, String label) {
    }

    public record Category(String code, String label, List<Option> actionTypes) {
    }

    /** 범주 코드 → 한글 이름. */
    public static final List<Category> CATEGORIES = List.of(
            new Category("MATERIAL", "소재", List.of(
                    new Option("LI_RATIO_ADJUST", "Li 투입비 조정"),
                    new Option("ADDITIVE_RATIO_ADJUST", "첨가제(Y·Al·Zr) 비율 조절"),
                    new Option("PRECURSOR_LOT_CHANGE", "전구체 LOT 교체/선별"),
                    new Option("LI_SOURCE_CHANGE", "Li원 교체"),
                    new Option("RAW_DRYING_STORAGE", "원료 건조/보관 조건 변경"),
                    new Option("IMPURITY_SUPPLIER_INQUIRY", "불순물 공급사 문의"))),
            new Category("MACHINE", "설비", List.of(
                    new Option("FURNACE_INSPECTION", "소성로 점검/수리"),
                    new Option("MILL_INSPECTION", "분쇄기 점검"),
                    new Option("MIXER_COOLER_INSPECTION", "혼합기/쿨러 점검"),
                    new Option("EQUIPMENT_CLEANING", "설비 청소"),
                    new Option("PREVENTIVE_MAINTENANCE", "예방 정비"))),
            new Category("METHOD", "방법", List.of(
                    new Option("SINTERING_PROFILE_RESET", "소성 프로파일 재설정"),
                    new Option("O2_SETTING_CHANGE", "O2 농도 설정 변경"),
                    new Option("MILLING_CONDITION_CHANGE", "분쇄 조건 변경"),
                    new Option("FEED_SPEED_CHANGE", "투입 속도 변경"),
                    new Option("SOP_REVISION", "SOP 개정"))),
            new Category("MAN", "사람", List.of(
                    new Option("DOUBLE_CHECK_PROCEDURE", "투입 실수 재발 방지"),
                    new Option("SAMPLING_STANDARDIZATION", "시료 채취 표준화/교육"),
                    new Option("SOP_TRAINING", "SOP 교육"),
                    new Option("HANDOVER_IMPROVEMENT", "인수인계 개선"))),
            new Category("MEASUREMENT", "측정", List.of(
                    new Option("EQUIPMENT_CALIBRATION", "분석 장비 교정"),
                    new Option("SAMPLING_REPRESENTATIVENESS", "시료 대표성 개선"),
                    new Option("MEASUREMENT_METHOD_CHANGE", "측정 방법 변경"),
                    new Option("EXTERNAL_ANALYSIS", "외부 분석 의뢰"),
                    new Option("REMEASUREMENT", "재측정"))),
            new Category("ENVIRONMENT", "환경", List.of(
                    new Option("HUMIDITY_CONTROL", "습도 관리"),
                    new Option("TEMP_DUST_CONTROL", "온도/분진 관리"),
                    new Option("SEASONAL_RESPONSE", "계절 변동 대응"),
                    new Option("STORAGE_ENV_IMPROVEMENT", "보관 환경 개선"))));

    /** 설비/존 선택지. */
    public static final List<Option> EQUIPMENTS = List.of(
            new Option("FURNACE", "소성로"),
            new Option("MILL", "분쇄기"),
            new Option("MIXER", "혼합기"),
            new Option("COOLER", "쿨러"),
            new Option("LAB", "분석실"),
            new Option("OTHER", "기타"));

    /** 상태 선택지 (표시 순서 = 진행 순서). */
    public static final List<Option> STATUSES = List.of(
            new Option("OPEN", "열림"),
            new Option("IN_PROGRESS", "진행 중"),
            new Option("VERIFIED", "검증 완료"),
            new Option("CLOSED", "닫음"));

    /** 조치 종류가 해당 범주의 것인지 확인한다. */
    public static boolean isValidActionType(String categoryCode, String actionTypeCode) {
        if (categoryCode == null || actionTypeCode == null) {
            return false;
        }
        return CATEGORIES.stream()
                .filter(c -> c.code().equals(categoryCode))
                .flatMap(c -> c.actionTypes().stream())
                .anyMatch(o -> o.code().equals(actionTypeCode));
    }

    /** 범주 코드가 5M1E 값인지 확인한다. */
    public static boolean isValidCategory(String categoryCode) {
        if (categoryCode == null) {
            return false;
        }
        return CATEGORIES.stream().anyMatch(c -> c.code().equals(categoryCode));
    }

    /** 설비 코드가 선택지 값인지 확인한다 (null은 선택 안 함이라 유효하다). */
    public static boolean isValidEquipment(String equipmentCode) {
        if (equipmentCode == null) {
            return true;
        }
        return EQUIPMENTS.stream().anyMatch(o -> o.code().equals(equipmentCode));
    }

    /** 범주 코드 → 조치 종류 코드 목록 (meta 응답용). */
    public static Map<String, List<Option>> actionTypesByCategory() {
        return CATEGORIES.stream().collect(
                java.util.stream.Collectors.toMap(
                        Category::code, Category::actionTypes));
    }
}
