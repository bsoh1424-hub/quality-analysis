package com.mes.auth.model;

import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ModelVersionRepository extends JpaRepository<ModelVersion, Long> {

    Optional<ModelVersion> findByJobId(String jobId);

    List<ModelVersion> findAllByOrderByCreatedAtDesc();
}
