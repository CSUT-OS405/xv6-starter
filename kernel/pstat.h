// Project: data structures shared by the kernel and user programs.
// Include after kernel/types.h.
#ifndef XV6_PSTAT_H
#define XV6_PSTAT_H

#define PINFO_NAMELEN 16

// One entry per process slot that is not UNUSED; filled by getprocs().
struct pinfo {
  int pid;
  int ppid;       // parent's pid, 0 if the process has no parent
  int state;      // enum procstate value (UNUSED=0 ... ZOMBIE=5)
  int priority;   // defined in Phase 2; 0 in Phase 1
  int level;      // defined in Phase 2; 0 in Phase 1
  int ctime;      // tick when the process was created
  int rtime;      // ticks spent RUNNING
  int wtime;      // ticks spent RUNNABLE (waiting in the ready queue)
  int stime;      // ticks spent SLEEPING (blocked)
  int nsched;     // number of times the scheduler dispatched it
  char name[PINFO_NAMELEN];
};

// Timing information of a reaped child; filled by waitx().
struct ptimes {
  int ctime;      // creation tick
  int etime;      // exit tick
  int rtime;      // ticks RUNNING
  int wtime;      // ticks RUNNABLE
  int stime;      // ticks SLEEPING
  int frtime;     // tick of first dispatch, -1 if it never ran
};

#endif
