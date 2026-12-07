CREATE TABLE `shiori_greetings` (
	`period` text PRIMARY KEY NOT NULL,
	`attempt_day` text NOT NULL,
	`batch_day` text,
	`lines` text
);
