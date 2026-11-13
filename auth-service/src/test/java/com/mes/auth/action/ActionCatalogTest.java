package com.mes.auth.action;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Map;
import org.junit.jupiter.api.Test;

/** 조치 등록 선택지·상태 전이 단위 테스트 (Spring 컨텍스트 없이 돈다).
 *  5M1E 구조가 깨지면(범주·조치 종류·전이표) 이 테스트가 잡는다. */
class ActionCatalogTest {

    @Test
    void sixCategories() {
        assertEquals(6, ActionCatalog.CATEGORIES.size());
        assertEquals(
                java.util.List.of("MATERIAL", "MACHINE", "METHOD",
                        "MAN", "MEASUREMENT", "ENVIRONMENT"),
                ActionCatalog.CATEGORIES.stream()
                        .map(ActionCatalog.Category::code).toList());
    }

    @Test
    void actionTypeCounts() {
        Map<String, Integer> expected = Map.of(
                "MATERIAL", 6,
                "MACHINE", 5,
                "METHOD", 5,
                "MAN", 4,
                "MEASUREMENT", 5,
                "ENVIRONMENT", 4);
        for (ActionCatalog.Category c : ActionCatalog.CATEGORIES) {
            assertEquals(expected.get(c.code()), c.actionTypes().size(),
                    c.code() + " 조치 종류 개수");
        }
    }

    @Test
    void actionTypeBelongsToItsCategory() {
        assertTrue(ActionCatalog.isValidActionType(
                "MATERIAL", "LI_RATIO_ADJUST"));
        assertTrue(ActionCatalog.isValidActionType(
                "METHOD", "SINTERING_PROFILE_RESET"));
        // 범주와 안 맞는 조치 종류는 유효하지 않다.
        assertFalse(ActionCatalog.isValidActionType(
                "MACHINE", "SINTERING_PROFILE_RESET"));
        assertFalse(ActionCatalog.isValidActionType(
                "MATERIAL", "NOT_A_TYPE"));
        assertFalse(ActionCatalog.isValidActionType(null, "LI_RATIO_ADJUST"));
    }

    @Test
    void statusTransitions() {
        assertTrue(ActionService.isTransitionAllowed(
                LotAction.Status.OPEN, LotAction.Status.IN_PROGRESS));
        assertTrue(ActionService.isTransitionAllowed(
                LotAction.Status.IN_PROGRESS, LotAction.Status.VERIFIED));
        assertTrue(ActionService.isTransitionAllowed(
                LotAction.Status.VERIFIED, LotAction.Status.CLOSED));
        assertTrue(ActionService.isTransitionAllowed(
                LotAction.Status.IN_PROGRESS, LotAction.Status.OPEN));
        assertTrue(ActionService.isTransitionAllowed(
                LotAction.Status.OPEN, LotAction.Status.CLOSED));
        // 건너뛰기는 안 된다.
        assertFalse(ActionService.isTransitionAllowed(
                LotAction.Status.OPEN, LotAction.Status.VERIFIED));
        assertFalse(ActionService.isTransitionAllowed(
                LotAction.Status.VERIFIED, LotAction.Status.IN_PROGRESS));
        assertFalse(ActionService.isTransitionAllowed(
                LotAction.Status.CLOSED, LotAction.Status.OPEN));
        assertFalse(ActionService.isTransitionAllowed(
                LotAction.Status.OPEN, LotAction.Status.OPEN));
    }
}
