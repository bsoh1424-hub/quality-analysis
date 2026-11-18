/*M!999999\- enable the sandbox mode */ 
-- MariaDB dump 10.19  Distrib 10.11.14-MariaDB, for debian-linux-gnu (x86_64)
--
-- Host: ::1    Database: mes_auth
-- ------------------------------------------------------
-- Server version	10.11.14-MariaDB-0ubuntu0.24.04.1

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `app_user`
--

DROP TABLE IF EXISTS `app_user`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `app_user` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `created_at` datetime(6) NOT NULL,
  `enabled` bit(1) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `role` enum('ADMIN','OPERATOR','VIEWER') NOT NULL,
  `username` varchar(50) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `UK3k4cplvh82srueuttfkwnylq0` (`username`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `app_user`
--

LOCK TABLES `app_user` WRITE;
/*!40000 ALTER TABLE `app_user` DISABLE KEYS */;
INSERT INTO `app_user` VALUES
(1,'2026-11-09 07:44:45.357732','','$2a$10$7kvkSjOkfNi6Ucz4ThJBy.aZrDbl83SIMlrMBabz31YUw9wnXLybi','ADMIN','admin'),
(2,'2026-11-09 07:44:45.673120','','$2a$10$ju7gezC/Qaj3JKHwePo9JOiD1WebjfJwlusUNrWAuk/q1noDZejey','OPERATOR','operator'),
(3,'2026-11-09 07:44:45.799594','','$2a$10$SQdP8FsMTls4Cs/xowfCW.YG5ME/lRGBqAtcWxeGq1NbkrurfoGZy','VIEWER','viewer');
/*!40000 ALTER TABLE `app_user` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `audit_log`
--

DROP TABLE IF EXISTS `audit_log`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `audit_log` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `action` varchar(30) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `ip` varchar(45) DEFAULT NULL,
  `method` varchar(10) DEFAULT NULL,
  `path` varchar(200) DEFAULT NULL,
  `resource` varchar(200) DEFAULT NULL,
  `status` int(11) DEFAULT NULL,
  `username` varchar(50) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=17 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `audit_log`
--

LOCK TABLES `audit_log` WRITE;
/*!40000 ALTER TABLE `audit_log` DISABLE KEYS */;
INSERT INTO `audit_log` VALUES
(1,'LOGIN_SUCCESS','2026-11-09 07:45:03.219614','127.0.0.1','POST','/api/auth/login','admin',200,'admin'),
(2,'LOGIN_SUCCESS','2026-11-09 07:45:08.454443','127.0.0.1','POST','/api/auth/login','operator',200,'operator'),
(3,'LOGIN_SUCCESS','2026-11-09 07:45:08.671264','127.0.0.1','POST','/api/auth/login','viewer',200,'viewer'),
(4,'LOGIN_SUCCESS','2026-11-09 07:45:22.681389','127.0.0.1','POST','/api/auth/login','admin',200,'admin'),
(5,'LOGIN_SUCCESS','2026-11-09 07:45:22.856654','127.0.0.1','POST','/api/auth/login','operator',200,'operator'),
(6,'LOGIN_SUCCESS','2026-11-09 07:45:23.001726','127.0.0.1','POST','/api/auth/login','viewer',200,'viewer'),
(7,'API_CALL','2026-11-09 07:46:39.060680','127.0.0.1','POST','/api/lots/LOT-0489/feedback','/api/lots/LOT-0489/feedback',200,'operator'),
(8,'API_CALL','2026-11-09 07:46:39.113020','127.0.0.1','POST','/api/lots/LOT-0489/actions','/api/lots/LOT-0489/actions',400,'operator'),
(9,'API_CALL','2026-11-09 07:46:49.674279','127.0.0.1','POST','/api/lots/LOT-0489/actions','/api/lots/LOT-0489/actions',200,'operator'),
(10,'API_CALL','2026-11-09 07:46:54.086182','127.0.0.1','PATCH','/api/actions/1','/api/actions/1',200,'operator'),
(11,'LOGIN_SUCCESS','2026-11-09 07:47:47.431143','127.0.0.1','POST','/api/auth/login','operator',200,'operator'),
(12,'LOGIN_SUCCESS','2026-11-09 08:07:56.902527','127.0.0.1','POST','/api/auth/login','admin',200,'admin'),
(13,'LOGIN_SUCCESS','2026-11-09 08:08:16.299014','127.0.0.1','POST','/api/auth/login','admin',200,'admin'),
(14,'LOGIN_SUCCESS','2026-11-10 00:46:57.176981','127.0.0.1','POST','/api/auth/login','admin',200,'admin'),
(15,'LOGIN_SUCCESS','2026-11-10 00:58:50.694211','127.0.0.1','POST','/api/auth/login','admin',200,'admin'),
(16,'LOGIN_SUCCESS','2026-11-10 01:32:41.715145','127.0.0.1','POST','/api/auth/login','admin',200,'admin');
/*!40000 ALTER TABLE `audit_log` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `cause_feedback`
--

DROP TABLE IF EXISTS `cause_feedback`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `cause_feedback` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `actual_cause` varchar(30) DEFAULT NULL,
  `author` varchar(50) NOT NULL,
  `comment` varchar(1000) DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  `defect_type` varchar(30) NOT NULL,
  `estimated_cause` varchar(30) DEFAULT NULL,
  `lot_id` varchar(20) NOT NULL,
  `verdict` enum('AGREE','DISAGREE','UNSURE') NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `cause_feedback`
--

LOCK TABLES `cause_feedback` WRITE;
/*!40000 ALTER TABLE `cause_feedback` DISABLE KEYS */;
INSERT INTO `cause_feedback` VALUES
(1,'LI_EXCESS','operator','v10 검증용 피드백','2026-11-09 07:46:39.043157','EXLI_HIGH','LI_EXCESS','LOT-0489','AGREE');
/*!40000 ALTER TABLE `cause_feedback` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `lot_action`
--

DROP TABLE IF EXISTS `lot_action`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `lot_action` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `action_type` varchar(40) NOT NULL,
  `assignee` varchar(50) DEFAULT NULL,
  `category` varchar(20) NOT NULL,
  `closed_at` datetime(6) DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  `created_by` varchar(50) NOT NULL,
  `defect_type` varchar(30) NOT NULL,
  `detail` varchar(1000) NOT NULL,
  `due_date` date DEFAULT NULL,
  `equipment` varchar(20) DEFAULT NULL,
  `estimated_cause` varchar(30) DEFAULT NULL,
  `lot_id` varchar(20) NOT NULL,
  `status` enum('CLOSED','IN_PROGRESS','OPEN','VERIFIED') NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `verification_result` varchar(1000) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `lot_action`
--

LOCK TABLES `lot_action` WRITE;
/*!40000 ALTER TABLE `lot_action` DISABLE KEYS */;
INSERT INTO `lot_action` VALUES
(1,'LI_RATIO_ADJUST','operator','MATERIAL',NULL,'2026-11-09 07:46:49.665126','operator','EXLI_HIGH','Li 투입비 1.07에서 1.05로 조정','2026-11-20','MIXER','LI_EXCESS','LOT-0489','IN_PROGRESS','2026-11-09 07:46:54.054278',NULL);
/*!40000 ALTER TABLE `lot_action` ENABLE KEYS */;
UNLOCK TABLES;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-11-10 10:43:50
