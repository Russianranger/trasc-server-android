/* Included in the pinned Termux PRoot syscall translator for linked games only.
 * Keep directory enumeration and ordinary files in the private tree. After
 * normal PRoot canonicalization only exact, approved read operations can see
 * the external bytes. Never mount the card as a guest drive. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <errno.h>

struct sd_pair { char *local, *card; };
static struct sd_pair *sd_pairs;
static size_t sd_count;
static int sd_compare(const void *a, const void *b)
{
	return strcmp(((const struct sd_pair *)a)->local, ((const struct sd_pair *)b)->local);
}
static void sd_bad_map(void)
{
	fprintf(stderr, "TRASC: invalid linked asset table. Relink the game folder.\n");
	exit(125);
}
static void sd_init(void)
{
	const char *path = getenv("TRASC_SD_TABLE");
	char line[2*PATH_MAX+2];
	FILE *fp = path ? fopen(path, "r") : NULL;
	unsigned int count;
	if (!fp || !fgets(line, sizeof line, fp) || sscanf(line, "TRASC1 %u", &count) != 1 ||
	    !count || count > 200000) sd_bad_map();
	sd_pairs = calloc(count, sizeof *sd_pairs);
	if (!sd_pairs) sd_bad_map();
	while (fgets(line, sizeof line, fp)) {
		char *eol = strchr(line, '\n'), *sep = strchr(line, '\t');
		if (!eol || !sep || sep > eol || sd_count >= count) sd_bad_map();
		*eol = *sep++ = '\0';
		if (line[0] != '/' || sep[0] != '/' || strlen(line) >= PATH_MAX ||
		    strlen(sep) >= PATH_MAX || strchr(sep, '\t')) sd_bad_map();
		sd_pairs[sd_count].local = strdup(line);
		sd_pairs[sd_count].card = strdup(sep);
		if (!sd_pairs[sd_count].local || !sd_pairs[sd_count].card) sd_bad_map();
		sd_count++;
	}
	if (ferror(fp) || sd_count != count) sd_bad_map();
	fclose(fp);
	qsort(sd_pairs, sd_count, sizeof *sd_pairs, sd_compare);
	for (size_t i = 1; i < sd_count; i++)
		if (!sd_compare(sd_pairs+i-1, sd_pairs+i)) sd_bad_map();
}
static int sd_translate(Tracee *tracee, char *path)
{
	struct sd_pair key = {path, NULL}, *found;
	word_t flags;
	if (!sd_pairs) sd_init();
	found = bsearch(&key, sd_pairs, sd_count, sizeof *sd_pairs, sd_compare);
	if (!found) return 0;
	switch (get_sysnum(tracee, CURRENT)) {
	case PR_open: case PR_openat:
		flags = peek_reg(tracee, CURRENT, get_sysnum(tracee,CURRENT) == PR_open ? SYSARG_2 : SYSARG_3);
		if ((flags & O_ACCMODE) != O_RDONLY || (flags & (O_TRUNC|O_CREAT|O_APPEND))) return -EROFS;
		break;
	case PR_access: case PR_faccessat: case PR_faccessat2:
		if (peek_reg(tracee, CURRENT, get_sysnum(tracee,CURRENT) == PR_access ? SYSARG_2 : SYSARG_3) & W_OK)
			return -EROFS;
		break;
	case PR_stat: case PR_stat64: case PR_oldstat: case PR_lstat: case PR_lstat64:
	case PR_fstatat64: case PR_newfstatat: case PR_statx:
	case PR_getxattr: case PR_listxattr: case PR_lgetxattr: case PR_llistxattr:
		break;
	case PR_readlink: case PR_readlinkat: return -EINVAL;
	default: return -EROFS;
	}
	strcpy(path, found->card);
	return 0;
}
