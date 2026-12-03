#if defined(__APPLE__)
#define _DARWIN_C_SOURCE
#elif !defined(__FreeBSD__)
#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include "store.h"

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#ifndef O_CLOEXEC
#define O_CLOEXEC 0
#endif
#ifndef F_DUPFD_CLOEXEC
#define F_DUPFD_CLOEXEC F_DUPFD
#endif
#ifndef O_NOFOLLOW
#error "The native store requires O_NOFOLLOW"
#endif
#ifndef O_DIRECTORY
#error "The native store requires O_DIRECTORY"
#endif

#define STORE_MANIFEST_LIMIT (1024U * 1024U)
#define STORE_PATH_LIMIT 4096U
#define STORE_COMPONENT_LIMIT 255U

struct NativeStore {
    int destination_fd;
    int generation_fd;
    int files_fd;
    int manifest_written;
    int finished;
    char *generation_id;
};

static int fail(int error)
{
    errno = error;
    return -1;
}

static int valid_component(const char *s, size_t n)
{
    size_t i, base = n;
    if (n == 0 || n > STORE_COMPONENT_LIMIT ||
        (n == 1 && s[0] == '.') || (n == 2 && s[0] == '.' && s[1] == '.'))
        return 0;
    if (s[n - 1] == '.' || s[n - 1] == ' ')
        return 0;
    for (i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x20 || c >= 0x7f || c == '\\' || c == ':' || c == '*' ||
            c == '?' || c == '"' || c == '<' || c == '>' || c == '|')
            return 0;
        if (s[i] == '.' && base == n)
            base = i;
    }
    if (base == 0)
        return 0;
    if ((base == 3 && (strncasecmp(s, "CON", 3) == 0 ||
                       strncasecmp(s, "PRN", 3) == 0 ||
                       strncasecmp(s, "AUX", 3) == 0 ||
                       strncasecmp(s, "NUL", 3) == 0)) ||
        (base == 4 && (strncasecmp(s, "COM", 3) == 0 ||
                       strncasecmp(s, "LPT", 3) == 0) &&
         s[3] >= '1' && s[3] <= '9'))
        return 0;
    return 1;
}

static int validate_path(const char *path)
{
    const char *p, *end;
    size_t n;
    if (path == NULL || path[0] == '\0' || path[0] == '/' ||
        strlen(path) > STORE_PATH_LIMIT)
        return 0;
    p = path;
    while (*p != '\0') {
        end = strchr(p, '/');
        n = end == NULL ? strlen(p) : (size_t)(end - p);
        if (!valid_component(p, n))
            return 0;
        if (end == NULL)
            break;
        p = end + 1;
        if (*p == '\0')
            return 0;
    }
    return 1;
}

static int valid_generation_id(const char *id)
{
    size_t i, n;
    if (id == NULL || (n = strlen(id)) == 0 || n > 96 ||
        strcmp(id, ".") == 0 || strcmp(id, "..") == 0)
        return 0;
    for (i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)id[i];
        if (!(isalnum(c) || c == '-' || c == '_' || c == '.'))
            return 0;
    }
    return id[n - 1] != '.';
}

static int ascii_equal_fold(const char *a, const char *b)
{
    while (*a && *b) {
        if (tolower((unsigned char)*a) != tolower((unsigned char)*b))
            return 0;
        ++a;
        ++b;
    }
    return *a == '\0' && *b == '\0';
}

/* Reject case aliases as well as exact collisions on case-sensitive hosts. */
/* Return 0 when absent, 1 for an exact name, and -1 for a case alias/error. */
static int find_component(int dirfd, const char *name, size_t length)
{
    DIR *dir;
    struct dirent *entry;
    int copy = openat(dirfd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC), result = 0, saved;
    char candidate[STORE_COMPONENT_LIMIT + 1];
    if (copy < 0)
        return -1;
    dir = fdopendir(copy);
    if (dir == NULL) {
        saved = errno;
        close(copy);
        return fail(saved);
    }
    memcpy(candidate, name, length);
    candidate[length] = '\0';
    errno = 0;
    while ((entry = readdir(dir)) != NULL) {
        if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0)
            continue;
        if (ascii_equal_fold(entry->d_name, candidate)) {
            result = strcmp(entry->d_name, candidate) == 0 ? 1 : -1;
            if (result < 0)
                errno = EEXIST;
            goto done;
        }
    }
    if (errno == 0)
        result = 0;
done:
    saved = errno;
    closedir(dir);
    if (result < 0)
        errno = saved == 0 ? EIO : saved;
    return result;
}

static int check_name_free(int dirfd, const char *name, size_t length)
{
    int result = find_component(dirfd, name, length);
    if (result == 0)
        return 0;
    if (result > 0)
        errno = EEXIST;
    return -1;
}

static int open_dir_at(int parent, const char *name)
{
    return openat(parent, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
}

static int walk_parent(int rootfd, const char *path, int create, int *parent_out,
                       char leaf[STORE_COMPONENT_LIMIT + 1])
{
    char *copy, *p, *slash;
    int current = -1, next, saved;
    size_t n;
    if (!validate_path(path))
        return fail(EINVAL);
    copy = strdup(path);
    if (copy == NULL)
        return -1;
    current = dup(rootfd);
    if (current < 0) {
        free(copy);
        return -1;
    }
    p = copy;
    for (;;) {
        slash = strchr(p, '/');
        if (slash == NULL)
            break;
        *slash = '\0';
        if (create) {
            int found = find_component(current, p, strlen(p));
            if (found < 0)
                goto error;
            if (found == 0 && mkdirat(current, p, 0700) != 0)
                goto error;
        }
        next = open_dir_at(current, p);
        if (next < 0)
            goto error;
        close(current);
        current = next;
        p = slash + 1;
    }
    n = strlen(p);
    memcpy(leaf, p, n + 1);
    *parent_out = current;
    free(copy);
    return 0;
error:
    saved = errno;
    close(current);
    free(copy);
    return fail(saved);
}

int native_store_begin(NativeStore **out, const char *destination,
                       const char *generation_id)
{
    int fd, result;
    if (out == NULL || destination == NULL || !valid_generation_id(generation_id))
        return fail(EINVAL);
    *out = NULL;
    fd = open(destination, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0)
        return -1;
    result = native_store_begin_fd(out, fd, generation_id);
    if (result != 0) {
        int saved = errno;
        close(fd);
        return fail(saved);
    }
    close(fd);
    return 0;
}

int native_store_begin_fd(NativeStore **out, int destination_fd,
                          const char *generation_id)
{
    struct stat st;
    NativeStore *s;
    int fd;
    if (out == NULL || destination_fd < 0 || !valid_generation_id(generation_id))
        return fail(EINVAL);
    *out = NULL;
    fd = fcntl(destination_fd, F_DUPFD_CLOEXEC, 0);
    if (fd < 0)
        return -1;
    if (fstat(fd, &st) != 0) {
        int saved = errno;
        close(fd);
        return fail(saved);
    }
    if (!S_ISDIR(st.st_mode) || st.st_uid != geteuid() || (st.st_mode & 077) != 0) {
        close(fd);
        return fail(EPERM);
    }
    s = calloc(1, sizeof(*s));
    if (s == NULL) {
        close(fd);
        return -1;
    }
    s->destination_fd = fd;
    s->generation_fd = -1;
    s->files_fd = -1;
    s->generation_id = strdup(generation_id);
    if (s->generation_id == NULL || mkdirat(fd, generation_id, 0700) != 0)
        goto error;
    s->generation_fd = open_dir_at(fd, generation_id);
    if (s->generation_fd < 0 || mkdirat(s->generation_fd, "files", 0700) != 0)
        goto error;
    s->files_fd = open_dir_at(s->generation_fd, "files");
    if (s->files_fd < 0)
        goto error;
    *out = s;
    return 0;
error:
    {
        int saved = errno;
        native_store_abort(s);
        return fail(saved);
    }
}

int native_store_mkdir(NativeStore *s, const char *relative_path)
{
    int parent, result, saved;
    char leaf[STORE_COMPONENT_LIMIT + 1];
    if (s == NULL || s->finished)
        return fail(EINVAL);
    if (walk_parent(s->files_fd, relative_path, 1, &parent, leaf) != 0)
        return -1;
    result = check_name_free(parent, leaf, strlen(leaf));
    if (result == 0)
        result = mkdirat(parent, leaf, 0700);
    else if (errno == EEXIST)
        result = -1;
    saved = errno;
    close(parent);
    if (result != 0)
        return fail(saved == 0 ? EEXIST : saved);
    return 0;
}

int native_store_open_new_file(NativeStore *s, const char *relative_path)
{
    int parent, fd, saved;
    char leaf[STORE_COMPONENT_LIMIT + 1];
    if (s == NULL || s->finished || walk_parent(s->files_fd, relative_path, 0,
                                                &parent, leaf) != 0)
        return -1;
    if (check_name_free(parent, leaf, strlen(leaf)) != 0) {
        saved = errno;
        close(parent);
        return fail(saved);
    }
    fd = openat(parent, leaf, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
                0600);
    saved = errno;
    close(parent);
    if (fd < 0)
        return fail(saved);
    return fd;
}

int native_store_write_manifest(NativeStore *s, const void *bytes, size_t length)
{
    int fd, saved;
    const unsigned char *p = bytes;
    size_t done = 0;
    if (s == NULL || s->finished || s->manifest_written || bytes == NULL ||
        length == 0 || length > STORE_MANIFEST_LIMIT)
        return fail(EINVAL);
    fd = openat(s->generation_fd, "manifest.json",
                O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd < 0)
        return -1;
    while (done < length) {
        ssize_t n = write(fd, p + done, length - done);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0) {
            saved = n == 0 ? EIO : errno;
            close(fd);
            return fail(saved);
        }
        done += (size_t)n;
    }
    if (fsync(fd) != 0) {
        saved = errno;
        close(fd);
        return fail(saved);
    }
    if (close(fd) != 0)
        return -1;
    s->manifest_written = 1;
    return 0;
}

static int sync_tree_fd(int fd)
{
    DIR *dir;
    struct dirent *entry;
    int copy = dup(fd), saved = 0, result = -1;
    struct stat st;
    if (copy < 0)
        return -1;
    dir = fdopendir(copy);
    if (dir == NULL) {
        saved = errno;
        close(copy);
        return fail(saved);
    }
    for (;;) {
        errno = 0;
        entry = readdir(dir);
        if (entry == NULL)
            break;
        int child;
        if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0)
            continue;
        if (fstatat(fd, entry->d_name, &st, AT_SYMLINK_NOFOLLOW) != 0) {
            saved = errno;
            goto done;
        }
        if (S_ISDIR(st.st_mode)) {
            child = open_dir_at(fd, entry->d_name);
            if (child < 0) {
                saved = errno;
                goto done;
            }
            if (sync_tree_fd(child) != 0) {
                saved = errno;
                close(child);
                goto done;
            }
            if (fsync(child) != 0) {
                saved = errno;
                close(child);
                goto done;
            }
            close(child);
        } else if (S_ISREG(st.st_mode)) {
            child = openat(fd, entry->d_name, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
            if (child < 0 || fstat(child, &st) != 0 || !S_ISREG(st.st_mode) ||
                fsync(child) != 0) {
                saved = errno == 0 ? EINVAL : errno;
                if (child >= 0)
                    close(child);
                goto done;
            }
            close(child);
        } else {
            saved = EINVAL;
            goto done;
        }
    }
    if (entry == NULL && errno != 0) {
        saved = errno;
        goto done;
    }
    result = 0;
done:
    closedir(dir);
    if (result != 0)
        return fail(saved == 0 ? EIO : saved);
    return 0;
}

static int remove_tree_contents(int fd)
{
    DIR *dir;
    struct dirent *entry;
    int copy = dup(fd), saved = 0, result = 0;
    struct stat st;
    if (copy < 0)
        return -1;
    dir = fdopendir(copy);
    if (dir == NULL) {
        saved = errno;
        close(copy);
        return fail(saved);
    }
    for (;;) {
        errno = 0;
        entry = readdir(dir);
        if (entry == NULL)
            break;
        if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0)
            continue;
        if (fstatat(fd, entry->d_name, &st, AT_SYMLINK_NOFOLLOW) != 0) {
            saved = errno;
            result = -1;
            break;
        }
        if (S_ISDIR(st.st_mode)) {
            int child = open_dir_at(fd, entry->d_name);
            if (child < 0 || remove_tree_contents(child) != 0) {
                saved = errno;
                if (child >= 0)
                    close(child);
                result = -1;
                break;
            }
            close(child);
            if (unlinkat(fd, entry->d_name, AT_REMOVEDIR) != 0) {
                saved = errno;
                result = -1;
                break;
            }
        } else if (unlinkat(fd, entry->d_name, 0) != 0) {
            saved = errno;
            result = -1;
            break;
        }
    }
    if (result == 0 && entry == NULL && errno != 0) {
        saved = errno;
        result = -1;
    }
    closedir(dir);
    if (result != 0)
        return fail(saved == 0 ? EIO : saved);
    return 0;
}

static void release_store(NativeStore *s)
{
    if (s == NULL)
        return;
    if (s->files_fd >= 0)
        close(s->files_fd);
    if (s->generation_fd >= 0)
        close(s->generation_fd);
    if (s->destination_fd >= 0)
        close(s->destination_fd);
    free(s->generation_id);
    free(s);
}

int native_store_commit(NativeStore *s)
{
    int marker = -1, manifest = -1, saved;
    if (s == NULL || s->finished)
        return fail(EINVAL);
    if (!s->manifest_written) {
        native_store_abort(s);
        return fail(EINVAL);
    }
    manifest = openat(s->generation_fd, "manifest.json", O_WRONLY | O_NOFOLLOW | O_CLOEXEC);
    if (manifest < 0 || fsync(manifest) != 0 || sync_tree_fd(s->files_fd) != 0 ||
        fsync(s->files_fd) != 0 || fsync(s->generation_fd) != 0)
        goto error;
    close(manifest);
    manifest = -1;
    marker = openat(s->generation_fd, "COMPLETE",
                    O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (marker < 0 || fsync(marker) != 0 || fsync(s->generation_fd) != 0 ||
        fsync(s->destination_fd) != 0)
        goto error;
    close(marker);
    s->finished = 1;
    release_store(s);
    return 0;
error:
    saved = errno;
    if (manifest >= 0)
        close(manifest);
    if (marker >= 0)
        close(marker);
    native_store_abort(s);
    return fail(saved);
}

void native_store_abort(NativeStore *s)
{
    if (s == NULL)
        return;
    if (!s->finished && s->generation_fd >= 0) {
        (void)remove_tree_contents(s->generation_fd);
        if (s->destination_fd >= 0 && s->generation_id != NULL)
            (void)unlinkat(s->destination_fd, s->generation_id, AT_REMOVEDIR);
    }
    s->finished = 1;
    release_store(s);
}
