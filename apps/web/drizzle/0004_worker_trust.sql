CREATE TABLE `release` (
	`revision` text PRIMARY KEY NOT NULL,
	`digest` text NOT NULL,
	`created_at` integer NOT NULL
);
--> statement-breakpoint
ALTER TABLE `simulation` ADD `check_of` text;--> statement-breakpoint
ALTER TABLE `simulation` ADD `verdict` text;--> statement-breakpoint
ALTER TABLE `worker` ADD `revision` text;