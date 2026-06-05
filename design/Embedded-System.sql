-- phpMyAdmin SQL Dump
-- version 5.2.1
-- https://www.phpmyadmin.net/
--
-- 主機： localhost
-- 產生時間： 2026 年 06 月 01 日 20:29
-- 伺服器版本： 10.4.28-MariaDB
-- PHP 版本： 8.2.4

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- 資料庫： `Embedded-System`
--

-- --------------------------------------------------------

--
-- 資料表結構 `chat_rooms`
--

CREATE TABLE `chat_rooms` (
  `id` int(11) NOT NULL,
  `name` varchar(100) NOT NULL,
  `is_group` tinyint(1) NOT NULL DEFAULT 1,
  `created_by` int(11) NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- --------------------------------------------------------

--
-- 資料表結構 `messages`
--

CREATE TABLE `messages` (
  `id` int(11) NOT NULL,
  `room_id` int(11) NOT NULL,
  `sender_id` int(11) NOT NULL,
  `method_id` int(11) NOT NULL,
  `plain_text` text NOT NULL,
  `encoded_text` text NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- --------------------------------------------------------

--
-- 資料表結構 `methods`
--

CREATE TABLE `methods` (
  `id` int(11) NOT NULL,
  `name` varchar(100) NOT NULL,
  `description` text DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- 傾印資料表的資料 `methods`
--

INSERT INTO `methods` (`id`, `name`, `description`) VALUES
(7, 'Morse Code', 'Convert letters and numbers to Morse code'),
(8, 'TEST', 'TEST'),
(13, 'test2', 'test2');

-- --------------------------------------------------------

--
-- 資料表結構 `method_rules`
--

CREATE TABLE `method_rules` (
  `id` bigint(20) NOT NULL,
  `method_id` int(11) NOT NULL,
  `plain_text` varchar(20) NOT NULL,
  `encoded_text` varchar(50) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- 傾印資料表的資料 `method_rules`
--

INSERT INTO `method_rules` (`id`, `method_id`, `plain_text`, `encoded_text`) VALUES
(182, 7, 'A', '.-'),
(183, 7, 'B', '-...'),
(184, 7, 'C', '-.-.'),
(185, 7, 'D', '-..'),
(186, 7, 'E', '.'),
(187, 7, 'F', '..-.'),
(188, 7, 'G', '--.'),
(189, 7, 'H', '....'),
(190, 7, 'I', '..'),
(191, 7, 'J', '.---'),
(192, 7, 'K', '-.-'),
(193, 7, 'L', '.-..'),
(194, 7, 'M', '--'),
(195, 7, 'N', '-.'),
(196, 7, 'O', '---'),
(197, 7, 'P', '.--.'),
(198, 7, 'Q', '--.-'),
(199, 7, 'R', '.-.'),
(200, 7, 'S', '...'),
(201, 7, 'T', '-'),
(202, 7, 'U', '..-'),
(203, 7, 'V', '...-'),
(204, 7, 'W', '.--'),
(205, 7, 'X', '-..-'),
(206, 7, 'Y', '-.--'),
(207, 7, 'Z', '--..'),
(208, 7, '0', '-----'),
(209, 7, '1', '.----'),
(210, 7, '2', '..---'),
(211, 7, '3', '...--'),
(212, 7, '4', '....-'),
(213, 7, '5', '.....'),
(214, 7, '6', '-....'),
(215, 7, '7', '--...'),
(216, 7, '8', '---..'),
(217, 7, '9', '----.'),
(218, 8, 'A', '-'),
(219, 8, 'B', '--'),
(220, 8, 'C', '---'),
(221, 8, 'D', '----'),
(222, 8, 'E', '-----'),
(223, 8, 'F', '------'),
(224, 8, 'G', '-------'),
(225, 8, 'H', '--------'),
(226, 8, 'I', '---------'),
(227, 8, 'J', '----------'),
(228, 8, 'K', '-----------'),
(229, 8, 'L', '------------'),
(230, 8, 'M', '-------------'),
(231, 8, 'N', '--------------'),
(232, 8, 'O', '---------------'),
(233, 8, 'P', '----------------'),
(234, 8, 'Q', '-----------------'),
(235, 8, 'R', '------------------'),
(236, 8, 'S', '-------------------'),
(237, 8, 'T', '--------------------'),
(238, 8, 'U', '---------------------'),
(239, 8, 'V', '----------------------'),
(240, 8, 'W', '-----------------------'),
(241, 8, 'X', '------------------------'),
(242, 8, 'Y', '-------------------------'),
(243, 8, 'Z', '--------------------------'),
(244, 8, '0', '.'),
(245, 8, '1', '..'),
(246, 8, '2', '...'),
(247, 8, '3', '....'),
(248, 8, '4', '.....'),
(249, 8, '5', '......'),
(250, 8, '6', '.......'),
(251, 8, '7', '........'),
(252, 8, '8', '.........'),
(253, 8, '9', '..........'),
(326, 13, 'A', '.-.......'),
(327, 13, 'B', '-...'),
(328, 13, 'C', '-.-.'),
(329, 13, 'D', '-..'),
(330, 13, 'E', '.'),
(331, 13, 'F', '..-.'),
(332, 13, 'G', '--.'),
(333, 13, 'H', '....'),
(334, 13, 'I', '..'),
(335, 13, 'J', '.---'),
(336, 13, 'K', '-.-'),
(337, 13, 'L', '.-..'),
(338, 13, 'M', '--'),
(339, 13, 'N', '-.'),
(340, 13, 'O', '---'),
(341, 13, 'P', '.--.'),
(342, 13, 'Q', '--.-'),
(343, 13, 'R', '.-.'),
(344, 13, 'S', '...'),
(345, 13, 'T', '-'),
(346, 13, 'U', '..-'),
(347, 13, 'V', '...-'),
(348, 13, 'W', '.--'),
(349, 13, 'X', '-..-'),
(350, 13, 'Y', '-.--'),
(351, 13, 'Z', '--..'),
(352, 13, '0', '-----'),
(353, 13, '1', '.----'),
(354, 13, '2', '..---'),
(355, 13, '3', '...--'),
(356, 13, '4', '....-'),
(357, 13, '5', '.....'),
(358, 13, '6', '-....'),
(359, 13, '7', '--...'),
(360, 13, '8', '---..'),
(361, 13, '9', '----.');

-- --------------------------------------------------------

--
-- 資料表結構 `morse_decode_logs`
--

CREATE TABLE `morse_decode_logs` (
  `id` int(11) NOT NULL,
  `user_id` int(11) DEFAULT NULL,
  `esp32_ip` varchar(50) DEFAULT NULL,
  `page` varchar(50) DEFAULT NULL,
  `method_id` int(11) DEFAULT NULL,
  `morse_code` varchar(100) NOT NULL,
  `dot_count` int(11) NOT NULL DEFAULT 0,
  `dash_count` int(11) NOT NULL DEFAULT 0,
  `success` tinyint(1) NOT NULL DEFAULT 0,
  `decoded_char` varchar(20) DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- --------------------------------------------------------

--
-- 資料表結構 `morse_signal_logs`
--

CREATE TABLE `morse_signal_logs` (
  `id` int(11) NOT NULL,
  `user_id` int(11) DEFAULT NULL,
  `esp32_ip` varchar(50) DEFAULT NULL,
  `morse_signal` varchar(10) NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- --------------------------------------------------------

--
-- 資料表結構 `room_members`
--

CREATE TABLE `room_members` (
  `room_id` int(11) NOT NULL,
  `user_id` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- --------------------------------------------------------

--
-- 資料表結構 `room_read_states`
--

CREATE TABLE `room_read_states` (
  `room_id` int(11) NOT NULL,
  `user_id` int(11) NOT NULL,
  `last_read_message_id` int(11) NOT NULL DEFAULT 0,
  `updated_at` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- --------------------------------------------------------

--
-- 資料表結構 `users`
--

CREATE TABLE `users` (
  `id` int(11) NOT NULL,
  `username` varchar(50) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT current_timestamp(),
  `buzzer_enabled` tinyint(1) NOT NULL DEFAULT 1,
  `face_enabled` tinyint(1) NOT NULL DEFAULT 0,
  `face_hash` longtext DEFAULT NULL,
  `face_image_path` varchar(255) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- 已傾印資料表的索引
--

--
-- 資料表索引 `chat_rooms`
--
ALTER TABLE `chat_rooms`
  ADD PRIMARY KEY (`id`),
  ADD KEY `created_by` (`created_by`);

--
-- 資料表索引 `messages`
--
ALTER TABLE `messages`
  ADD PRIMARY KEY (`id`),
  ADD KEY `room_id` (`room_id`),
  ADD KEY `sender_id` (`sender_id`),
  ADD KEY `method_id` (`method_id`);

--
-- 資料表索引 `methods`
--
ALTER TABLE `methods`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `name` (`name`);

--
-- 資料表索引 `method_rules`
--
ALTER TABLE `method_rules`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `method_id` (`method_id`,`plain_text`),
  ADD UNIQUE KEY `method_id_2` (`method_id`,`encoded_text`);

--
-- 資料表索引 `morse_decode_logs`
--
ALTER TABLE `morse_decode_logs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_user_created` (`user_id`,`created_at`),
  ADD KEY `idx_method_id` (`method_id`),
  ADD KEY `idx_success` (`success`),
  ADD KEY `idx_decoded_char` (`decoded_char`);

--
-- 資料表索引 `morse_signal_logs`
--
ALTER TABLE `morse_signal_logs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `idx_user_created` (`user_id`,`created_at`),
  ADD KEY `idx_morse_signal` (`morse_signal`);

--
-- 資料表索引 `room_members`
--
ALTER TABLE `room_members`
  ADD PRIMARY KEY (`room_id`,`user_id`),
  ADD KEY `user_id` (`user_id`);

--
-- 資料表索引 `room_read_states`
--
ALTER TABLE `room_read_states`
  ADD PRIMARY KEY (`room_id`,`user_id`),
  ADD KEY `user_id` (`user_id`);

--
-- 資料表索引 `users`
--
ALTER TABLE `users`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `username` (`username`);

--
-- 在傾印的資料表使用自動遞增(AUTO_INCREMENT)
--

--
-- 使用資料表自動遞增(AUTO_INCREMENT) `chat_rooms`
--
ALTER TABLE `chat_rooms`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=18;

--
-- 使用資料表自動遞增(AUTO_INCREMENT) `messages`
--
ALTER TABLE `messages`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=66;

--
-- 使用資料表自動遞增(AUTO_INCREMENT) `methods`
--
ALTER TABLE `methods`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=14;

--
-- 使用資料表自動遞增(AUTO_INCREMENT) `method_rules`
--
ALTER TABLE `method_rules`
  MODIFY `id` bigint(20) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=362;

--
-- 使用資料表自動遞增(AUTO_INCREMENT) `morse_decode_logs`
--
ALTER TABLE `morse_decode_logs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=42;

--
-- 使用資料表自動遞增(AUTO_INCREMENT) `morse_signal_logs`
--
ALTER TABLE `morse_signal_logs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=260;

--
-- 使用資料表自動遞增(AUTO_INCREMENT) `users`
--
ALTER TABLE `users`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=18;

--
-- 已傾印資料表的限制式
--

--
-- 資料表的限制式 `chat_rooms`
--
ALTER TABLE `chat_rooms`
  ADD CONSTRAINT `chat_rooms_ibfk_1` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`) ON DELETE CASCADE;

--
-- 資料表的限制式 `messages`
--
ALTER TABLE `messages`
  ADD CONSTRAINT `messages_ibfk_1` FOREIGN KEY (`room_id`) REFERENCES `chat_rooms` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `messages_ibfk_2` FOREIGN KEY (`sender_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `messages_ibfk_3` FOREIGN KEY (`method_id`) REFERENCES `methods` (`id`);

--
-- 資料表的限制式 `method_rules`
--
ALTER TABLE `method_rules`
  ADD CONSTRAINT `method_rules_ibfk_1` FOREIGN KEY (`method_id`) REFERENCES `methods` (`id`);

--
-- 資料表的限制式 `room_members`
--
ALTER TABLE `room_members`
  ADD CONSTRAINT `room_members_ibfk_1` FOREIGN KEY (`room_id`) REFERENCES `chat_rooms` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `room_members_ibfk_2` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE;

--
-- 資料表的限制式 `room_read_states`
--
ALTER TABLE `room_read_states`
  ADD CONSTRAINT `room_read_states_ibfk_1` FOREIGN KEY (`room_id`) REFERENCES `chat_rooms` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `room_read_states_ibfk_2` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE;
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
