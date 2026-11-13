package com.mes.auth.feedback;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CauseFeedbackRepository extends JpaRepository<CauseFeedback, Long> {

    List<CauseFeedback> findByLotIdOrderByCreatedAtDesc(String lotId);

    List<CauseFeedback> findByLotIdIn(List<String> lotIds);
}
