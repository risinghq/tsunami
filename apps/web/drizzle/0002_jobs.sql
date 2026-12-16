CREATE TABLE `enrollment` (
	`id` text PRIMARY KEY NOT NULL,
	`code_hash` text NOT NULL,
	`institution` text NOT NULL,
	`created_at` integer NOT NULL,
	`expires_at` integer NOT NULL,
	`worker_id` text
);
--> statement-breakpoint
CREATE UNIQUE INDEX `enrollment_code_hash_unique` ON `enrollment` (`code_hash`);--> statement-breakpoint
CREATE TABLE `forecast` (
	`event` text PRIMARY KEY NOT NULL,
	`origin` text NOT NULL,
	`summary` text NOT NULL
);
--> statement-breakpoint
CREATE INDEX `forecast_origin_idx` ON `forecast` (`origin`);--> statement-breakpoint
CREATE TABLE `worker` (
	`id` text PRIMARY KEY NOT NULL,
	`name` text NOT NULL,
	`institution` text NOT NULL,
	`token_hash` text NOT NULL,
	`created_at` integer NOT NULL,
	`revoked_at` integer,
	`last_seen_at` integer,
	`last_host` text
);
--> statement-breakpoint
CREATE UNIQUE INDEX `worker_token_hash_unique` ON `worker` (`token_hash`);--> statement-breakpoint
PRAGMA defer_foreign_keys = true;--> statement-breakpoint
CREATE TABLE `__new_simulation` (
	`id` text PRIMARY KEY NOT NULL,
	`user_id` text,
	`params` text NOT NULL,
	`model` text NOT NULL,
	`status` text DEFAULT 'queued' NOT NULL,
	`details` text,
	`step` text,
	`step_index` integer,
	`total_steps` integer,
	`calculation` text,
	`travel_times` text,
	`outputs` text DEFAULT '[]' NOT NULL,
	`documents` text DEFAULT '{}' NOT NULL,
	`error` text,
	`attempt` integer DEFAULT 0 NOT NULL,
	`available_at` integer,
	`lease_token` text,
	`lease_expires_at` integer,
	`worker_id` text,
	`created_at` integer NOT NULL,
	`started_at` integer,
	`finished_at` integer,
	FOREIGN KEY (`user_id`) REFERENCES `user`(`id`) ON UPDATE no action ON DELETE cascade
);
--> statement-breakpoint
INSERT INTO `__new_simulation`("id", "user_id", "params", "model", "created_at") SELECT "id", "user_id", "params", "model", "created_at" FROM `simulation`;--> statement-breakpoint
DROP TABLE `simulation`;--> statement-breakpoint
ALTER TABLE `__new_simulation` RENAME TO `simulation`;--> statement-breakpoint
CREATE INDEX `simulation_user_created_at_idx` ON `simulation` (`user_id`,`created_at`);--> statement-breakpoint
CREATE INDEX `simulation_status_available_at_idx` ON `simulation` (`status`,`available_at`);