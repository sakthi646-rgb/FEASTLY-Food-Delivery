-- FEASTLY MySQL 8.0 Database & User Setup Script
-- Run this script as MySQL root / privileged user in MySQL Workbench or CLI.
-- Replace 'CHANGE_ME_STRONG_PASSWORD' with your chosen password before executing.

CREATE DATABASE IF NOT EXISTS `food_delivery_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE DATABASE IF NOT EXISTS `food_delivery_test_db`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'food_user'@'localhost'
  IDENTIFIED BY 'CHANGE_ME_STRONG_PASSWORD';

GRANT ALL PRIVILEGES ON `food_delivery_db`.* TO 'food_user'@'localhost';
GRANT ALL PRIVILEGES ON `food_delivery_test_db`.* TO 'food_user'@'localhost';
FLUSH PRIVILEGES;
