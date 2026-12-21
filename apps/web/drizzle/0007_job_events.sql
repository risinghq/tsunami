CREATE TABLE `job_event` (
	`id` integer PRIMARY KEY AUTOINCREMENT NOT NULL,
	`job_id` text NOT NULL,
	`kind` text NOT NULL,
	`attempt` integer NOT NULL,
	`worker_id` text,
	`revision` text,
	`step` text,
	`error_type` text,
	`message` text,
	`traceback` text,
	`created_at` integer NOT NULL,
	FOREIGN KEY (`job_id`) REFERENCES `job`(`id`) ON UPDATE no action ON DELETE cascade
);
--> statement-breakpoint
CREATE INDEX `job_event_job_id_idx` ON `job_event` (`job_id`);