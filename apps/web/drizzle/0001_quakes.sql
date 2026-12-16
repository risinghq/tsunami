CREATE TABLE `quake` (
	`number` integer PRIMARY KEY NOT NULL,
	`origin` text NOT NULL,
	`summary` text NOT NULL,
	`documents` text NOT NULL
);
--> statement-breakpoint
CREATE INDEX `quake_origin_idx` ON `quake` (`origin`);