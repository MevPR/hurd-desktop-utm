/* forkfd: fork while other threads do I/O on file descriptors.  Each
   I/O call takes the descriptor's port cell lock; a thread stopped by
   fork while holding it used to leave the cell locked in the child,
   whose open() (which visits every cell) then never returned.
   Reports children that have not exited after 20 s.  */
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define NFD 64
static int fds[NFD];
static volatile int stop;

static void *worker (void *arg)
{
  long k = (long) arg;
  struct stat st;
  char c;
  unsigned i = k;
  while (!stop)
    {
      int fd = fds[i++ % NFD];
      fstat (fd, &st);
      pread (fd, &c, 1, 0);
    }
  return NULL;
}

int main (int argc, char **argv)
{
  int n = argc > 1 ? atoi (argv[1]) : 1000, nt = argc > 2 ? atoi (argv[2]) : 8;
  int i, hung = 0;
  pthread_t th;
  for (i = 0; i < NFD; i++)
    fds[i] = open ("/etc/services", O_RDONLY);
  for (long k = 0; k < nt; k++)
    pthread_create (&th, NULL, worker, (void *) k);
  for (i = 0; i < n; i++)
    {
      pid_t p = fork ();
      if (p == 0)
        {
          int fd = open ("/dev/null", O_RDONLY);
          _exit (fd < 0);
        }
      time_t t0 = time (NULL);
      int st;
      while (waitpid (p, &st, WNOHANG) == 0)
        {
          if (time (NULL) - t0 > 20)
            {
              printf ("fork %d: child %d stuck\n", i, p);
              fflush (stdout);
              hung++;
              break;
            }
          usleep (1000);
        }
      if (hung >= 3)
        break;
    }
  stop = 1;
  printf ("%d forks, %d children stuck\n", i, hung);
  return hung != 0;
}
