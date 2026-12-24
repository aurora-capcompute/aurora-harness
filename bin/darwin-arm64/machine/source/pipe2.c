// pipe2 for a Mac. macOS has one since 27 and brew's glib, built there, calls
// it: linked to that one, QEMU does not even load on a macOS before.
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>

int pipe2(int fds[2], int flags) {
  if (flags & ~(O_CLOEXEC | O_NONBLOCK)) {
    errno = EINVAL;
    return -1;
  }
  int ends[2];
  if (pipe(ends) != 0) return -1;
  for (int i = 0; i < 2; i++) {
    if (((flags & O_CLOEXEC) && fcntl(ends[i], F_SETFD, FD_CLOEXEC) != 0) ||
        ((flags & O_NONBLOCK) && fcntl(ends[i], F_SETFL, O_NONBLOCK) != 0)) {
      int why = errno;
      close(ends[0]);
      close(ends[1]);
      errno = why;
      return -1;
    }
  }
  fds[0] = ends[0];
  fds[1] = ends[1];
  return 0;
}
