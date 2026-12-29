// SPDX-FileCopyrightText: 2026 GhfunNiHe
// SPDX-License-Identifier: LicenseRef-MITNC-1.1
// Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to MITNC-1.1.txt
#pragma once

#include <stdbool.h>
#include <stdint.h>
#include <sys/types.h>

/* One byte on connect and on each change, in Wayland quarter turns (0..3). */
#define PIANO_ROTATION_SOCKET "piano-rotation/transform"

struct piano_rotation {
	int fd;
	uid_t uid;
	bool received;
	uint8_t transform;
	uint64_t next_check;
};

/* Start with .fd = -1. A disconnected display defaults to landscape. */
bool piano_rotation_connect(struct piano_rotation *rotation, const char *runtime, uid_t uid);
void piano_rotation_check_session(struct piano_rotation *rotation, uint64_t now_ns);
bool piano_rotation_read(struct piano_rotation *rotation);
void piano_rotation_close(struct piano_rotation *rotation);
