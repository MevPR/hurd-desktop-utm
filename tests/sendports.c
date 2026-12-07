/* sendports: sendmsg a descriptor (SCM_RIGHTS) over a Unix socket whose
   peer has been closed, N times.  Each send fails with EPIPE; pflocal
   used to release the passed port right twice then ("pflocal ...
   deallocating a bogus port" in the syslog).  */
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

int main (int argc, char **argv)
{
  int n = argc > 1 ? atoi (argv[1]) : 100, epipe = 0, other = 0;
  int fd = open ("/etc/services", O_RDONLY);
  signal (SIGPIPE, SIG_IGN);
  for (int i = 0; i < n; i++)
    {
      int sv[2];
      char c = 'x';
      char cbuf[CMSG_SPACE (sizeof (int))];
      struct iovec iov = { &c, 1 };
      struct msghdr m = { 0 };
      struct cmsghdr *cm;
      socketpair (AF_UNIX, SOCK_STREAM, 0, sv);
      close (sv[1]);
      m.msg_iov = &iov;
      m.msg_iovlen = 1;
      m.msg_control = cbuf;
      m.msg_controllen = sizeof cbuf;
      cm = CMSG_FIRSTHDR (&m);
      cm->cmsg_level = SOL_SOCKET;
      cm->cmsg_type = SCM_RIGHTS;
      cm->cmsg_len = CMSG_LEN (sizeof (int));
      memcpy (CMSG_DATA (cm), &fd, sizeof (int));
      if (sendmsg (sv[0], &m, 0) < 0)
        {
          if (errno == EPIPE)
            epipe++;
          else
            other++;
        }
      close (sv[0]);
    }
  printf ("%d sends: %d EPIPE, %d other errors\n", n, epipe, other);
  return 0;
}
