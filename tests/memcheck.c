/* memcheck: allocate more memory than the RAM, fill every page with a
   pattern that depends on block, word and pass, and verify it on the
   next pass, so that pages lost or mixed up while paging out and in are
   found.  memcheck MB PASSES [THREADS] */
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define BLOCK (1u << 20)
static size_t nblocks; static int passes, nthreads;
static uint64_t **blocks; static volatile long errors;

static inline uint64_t pat (size_t b, size_t w, int pass)
{ return ((uint64_t) b << 40) ^ ((uint64_t) w << 8) ^ (uint64_t) pass * 0x9e3779b97f4a7c15ull; }

static void *run (void *arg)
{
  long t = (long) arg;
  for (int p = 0; p < passes; p++)
    for (size_t b = t; b < nblocks; b += nthreads)
      {
        uint64_t *q = blocks[b];
        for (size_t w = 0; w < BLOCK / 8; w++)
          {
            if (p > 0 && q[w] != pat (b, w, p - 1))
              {
                if (__sync_fetch_and_add (&errors, 1) < 10)
                  fprintf (stderr, "pass %d block %zu word %zu: %016llx != %016llx\n", p, b, w,
                           (unsigned long long) q[w], (unsigned long long) pat (b, w, p - 1));
              }
            q[w] = pat (b, w, p);
          }
      }
  return NULL;
}

int main (int argc, char **argv)
{
  size_t mb = argc > 1 ? strtoul (argv[1], 0, 10) : 1536;
  passes = argc > 2 ? atoi (argv[2]) : 3;
  nthreads = argc > 3 ? atoi (argv[3]) : 4;
  nblocks = mb;
  blocks = calloc (nblocks, sizeof *blocks);
  for (size_t b = 0; b < nblocks; b++)
    if (!(blocks[b] = malloc (BLOCK))) { fprintf (stderr, "malloc failed at %zu MB\n", b); return 2; }
  time_t t0 = time (0);
  pthread_t th[64];
  for (long t = 0; t < nthreads; t++) pthread_create (&th[t], 0, run, (void *) t);
  for (long t = 0; t < nthreads; t++) pthread_join (th[t], 0);
  printf ("memcheck %zu MB, %d passes, %d threads: %ld errors, %ld s\n", mb, passes, nthreads, errors, (long) (time (0) - t0));
  return errors != 0;
}
