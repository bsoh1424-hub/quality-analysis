package com.mes.auth.action;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface LotActionRepository extends JpaRepository<LotAction, Long> {

    List<LotAction> findByLotIdOrderByCreatedAtDesc(String lotId);

    /** 조치 큐용 필터 조회 (status·category가 null이면 필터를 안 건다).
     *  정렬은 ActionService에서 한다 (상태 순서 + 생성일 내림차순). */
    @Query("""
            SELECT a FROM LotAction a
            WHERE (:status IS NULL OR a.status = :status)
              AND (:category IS NULL OR a.category = :category)
            """)
    List<LotAction> findQueue(@Param("status") LotAction.Status status,
                              @Param("category") String category);
}
