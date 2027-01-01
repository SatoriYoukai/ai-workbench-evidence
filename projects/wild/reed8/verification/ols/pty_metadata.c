/* Linux PTY adapter for the AppImage's libserialport 0.1.1.
 * Only the selected private PTY gets synthetic identification and passive
 * modem lines. No read, write, open, poll or protocol functions are replaced.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <stdarg.h>
#include <unistd.h>

static const char *selected(void)
{
    const char *s = getenv("REED_OLS_PTY");
    if (!s || strncmp(s, "/dev/pts/", 9) || !s[9] ||
            strspn(s + 9, "0123456789") != strlen(s + 9))
        return NULL;
    return s;
}

static int private_metadata(const char *path)
{
    const char *s = selected();
    const char prefix[] = "/sys/class/tty/";
    return s && !strncmp(path, prefix, sizeof(prefix) - 1)
             && !strcmp(path + sizeof(prefix) - 1, s + 5);
}

int __lxstat(int version, const char *path, struct stat *buf)
{
    int (*next)(int, const char *, struct stat *) = dlsym(RTLD_NEXT, "__lxstat");
    int result = next(version, path, buf);
    if (result < 0 && errno == ENOENT && private_metadata(path)) {
        memset(buf, 0, sizeof(*buf));
        buf->st_mode = S_IFLNK | 0777;
        return 0;
    }
    return result;
}

ssize_t readlink(const char *path, char *target, size_t size)
{
    ssize_t (*next)(const char *, char *, size_t) = dlsym(RTLD_NEXT, "readlink");
    if (private_metadata(path)) {
        const char label[] = "../../devices/virtual/tty/reed-pty";
        size_t n = size < sizeof(label) - 1 ? size : sizeof(label) - 1;
        memcpy(target, label, n);
        return (ssize_t)n;
    }
    return next(path, target, size);
}

int ioctl(int fd, unsigned long request, ...)
{
    int (*next)(int, unsigned long, ...) = dlsym(RTLD_NEXT, "ioctl");
    va_list args;
    void *value;
    int result;
    va_start(args, request);
    value = va_arg(args, void *);
    va_end(args);
    result = next(fd, request, value);
    if (result < 0 && errno == ENOTTY &&
            (request == TIOCMGET || request == TIOCMBIS || request == TIOCMBIC)) {
        char path[128];
        const char *s = selected();
        if (s && !ttyname_r(fd, path, sizeof(path)) && !strcmp(path, s)) {
            if (request == TIOCMGET)
                *(int *)value = 0;
            return 0;
        }
    }
    return result;
}
