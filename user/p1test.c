// Public tests for Phase 1 (getppid, getprocs, waitx).
// Easiest way to run them: "python3 tests/run.py" outside xv6.
// Inside xv6: "p1test" runs everything, "p1test getprocs" only one part.
// Do not change this file: the grader uses its own copy.
#include "kernel/types.h"
#include "kernel/param.h"
#include "kernel/pstat.h"
#include "user/user.h"

// Weak declarations: p1test builds even before you add these system calls.
// A call you have not added yet has address 0, and its tests are skipped.
int getppid(void) __attribute__((weak));
int getprocs(struct pinfo *, int) __attribute__((weak));
int waitx(int *, struct ptimes *) __attribute__((weak));

static int fails = 0, skipped = 0;
#define CHECK(c, msg) do { if(c) printf("  ok   %s\n", msg); \
  else { printf("  FAIL %s (line %d)\n", msg, __LINE__); fails++; } } while(0)

static struct pinfo tab[NPROC];
static volatile unsigned sink;

// Calibration granularity. Keep it large: every uptime() call is a
// system call, and thousands of them per tick would distort the result.
#define CAL_CHUNK 200000

static void
spin(uint64 iters)
{
  volatile unsigned x = 0;
  for(uint64 i = 0; i < iters; i++)
    x += i;
  sink = x;
}

static uint64
iters_per_tick(void)
{
  int t = uptime();
  while(uptime() == t)
    ;
  t = uptime();
  uint64 n = 0;
  while(uptime() - t < 3){
    spin(CAL_CHUNK);
    n += CAL_CHUNK;
  }
  return n / 3;
}

// Returns 0 (and says why) if the system call f is not there yet.
static int
have(void *f, char *name)
{
  if(f == 0){
    printf("  SKIP %s() is not added yet (user/usys.pl, user/user.h)\n", name);
    skipped = 1;
  }
  return f != 0;
}

static struct pinfo *
find(int n, int pid)
{
  for(int i = 0; i < n; i++)
    if(tab[i].pid == pid)
      return &tab[i];
  return 0;
}

static void
test_getppid(void)
{
  printf("getppid:\n");
  if(!have(getppid, "getppid"))
    return;
  int me = getpid();
  int pid = fork();
  if(pid == 0)
    exit(getppid() == me ? 0 : 1);
  int st = -1;
  wait(&st);
  CHECK(st == 0, "child's getppid() equals parent's pid");
  CHECK(getppid() > 0, "p1test has a parent (the shell)");
}

static void
test_getprocs(void)
{
  printf("getprocs:\n");
  if(!have(getprocs, "getprocs"))
    return;
  int n = getprocs(tab, NPROC);
  CHECK(n >= 3, "at least init, sh and p1test are listed");
  struct pinfo *me = find(n, getpid());
  CHECK(me != 0, "caller appears in the list");
  if(me){
    CHECK(me->state == 4, "caller's state is RUNNING");
    CHECK(strcmp(me->name, "p1test") == 0, "caller's name is p1test");
    if(have(getppid, "getppid"))
      CHECK(me->ppid == getppid(), "caller's ppid matches getppid()");
  }
  struct pinfo *init = find(n, 1);
  CHECK(init && init->ppid == 0 && strcmp(init->name, "init") == 0, "pid 1 is init with ppid 0");
  CHECK(getprocs(tab, 1) == 1, "max=1 returns 1 entry");
  CHECK(getprocs(tab, 0) == 0, "max=0 returns 0");
  CHECK(getprocs((struct pinfo *)0x3000000000UL, NPROC) == -1, "bad user pointer returns -1");

  // The child blocks in read() on an empty pipe. (A child in pause()
  // would not do: xv6 wakes every pause()r on every tick.)
  int fd[2];
  char b;
  pipe(fd);
  int pid = fork();
  if(pid == 0){
    close(fd[1]);
    read(fd[0], &b, 1);
    exit(0);
  }
  close(fd[0]);
  pause(3);
  n = getprocs(tab, NPROC);
  struct pinfo *c = find(n, pid);
  CHECK(c && c->state == 2, "a child blocked in read() is SLEEPING");
  CHECK(c && c->ppid == getpid(), "child's ppid is the caller");
  close(fd[1]);                   // EOF wakes the child
  wait(0);
}

static void
test_waitx(uint64 ipt)
{
  printf("waitx:\n");
  if(!have(waitx, "waitx"))
    return;
  int pid = fork();
  if(pid == 0){
    spin(ipt * 10);
    exit(7);
  }
  int st = -1;
  struct ptimes t;
  int r = waitx(&st, &t);
  CHECK(r == pid, "waitx returns the child's pid");
  CHECK(st == 7, "waitx returns the exit status");
  CHECK(t.rtime >= 6, "CPU-bound child (~10 ticks of work) has rtime >= 6");
  CHECK(t.etime >= t.ctime, "etime >= ctime");
  CHECK(t.frtime >= t.ctime && t.frtime <= t.etime, "ctime <= frtime <= etime");
  int ta = t.etime - t.ctime, sum = t.rtime + t.wtime + t.stime;
  CHECK(sum >= ta - 2 && sum <= ta + 2, "rtime + wtime + stime ~= turnaround (+-2)");

  pid = fork();
  if(pid == 0){
    pause(10);
    exit(0);
  }
  r = waitx(0, &t);
  CHECK(r == pid, "waitx accepts a null status pointer");
  CHECK(t.stime >= 8 && t.rtime <= 2, "pause(10) child: stime >= 8, rtime <= 2");
  CHECK(waitx(0, &t) == -1, "waitx with no children returns -1");
}

static int
want(int argc, char *argv[], char *part)
{
  if(argc < 2)
    return 1;
  for(int i = 1; i < argc; i++)
    if(strcmp(argv[i], part) == 0)
      return 1;
  return 0;
}

int
main(int argc, char *argv[])
{
  for(int i = 1; i < argc; i++){
    if(strcmp(argv[i], "getppid") && strcmp(argv[i], "getprocs") && strcmp(argv[i], "waitx")){
      printf("usage: p1test [getppid] [getprocs] [waitx]\n");
      exit(1);
    }
  }
  if(want(argc, argv, "getppid"))
    test_getppid();
  if(want(argc, argv, "getprocs"))
    test_getprocs();
  if(want(argc, argv, "waitx"))
    test_waitx(iters_per_tick());
  if(fails == 0 && !skipped)
    printf("p1test: ALL TESTS PASSED\n");
  else if(fails == 0)
    printf("p1test: no test failed, but some were skipped\n");
  else
    printf("p1test: %d TEST(S) FAILED\n", fails);
  exit(fails != 0 || skipped);
}
