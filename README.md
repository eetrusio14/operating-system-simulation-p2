# Project 2 - Operating System Simulation (Multiple Process Scheduling)

**Course:** CSAS 3111
**Group:** Kyle Collins, Joseph Lodge, Antonio Marin, and Emma Trusio
**Professor:** Professor Ashlin Johnsy
**Date:** October 27, 2025

---

## Configuration
- `RAM_SIZE = 2048` words
- `PAGE_SIZE = 64`  words/page
- `L1_SIZE = 64`, `L2_SIZE = 128` (FIFO caches)

# System Overview
This project builds off **Project 1** by taking our basic CPU and memory systems and turning them into a working simulation of an **operating system** scheduling and handling multiple processes at a time.

The system boots a kernel that creates several sample processes (CPU-bound, I/O bound, mixed, etc). Each process gets:
- its own page table,
- a PCB (Program Counter, Registers, Flags, State),
- and a spot in the ready queue.

The **CPU** executes one instruction at a time. Memory accesses go through an **MMU** that translates virtual to physical addresses and consults the **L1** then **L2** (both FIFO caches) before going to the **RAM**. A **timer interrupt** forces preemption, so processes rotate fairly (Round Robin). **I/O** simulates blocking; an interrupt later wakes the process and returns it to **READY** state.

---

### Module 1 - CPU and Instruction Cycle

- **Data**
    - **Program Counter (PC)**: Next instruction to be fetched
    - **Registers**: General purpose integer registers (kept in PCB)
    - **Flags**: `Z` (Zero) and `N` (Negative)

- **Instruction Set**
    - **ALU / Logic**: `ADD`, `SUB`, `MUL`, `DIV`, `AND`, `OR`, `NOP`
    - **Memory**: `LOAD`, `STORE` -> both call `MMU.read(pid, vaddr)` / `MMU.write(pid, vaddr, value)`
    - **Jumps**: `JMP`, `JZ` (uses flags set by `CPU._update_flags(value)`)
    - **System**: `SYSCALL` (drops into kernel), traps on invalid op / div-zero

- **Registers and Flags**
    - Per-process state of PC, registers, and flags are stored in the PCB (`PCB.registers`, `PCB.flags`, `PCB.pc`), and loaded / saved by the dispatcher (`CPU.dispatch(next_pid)`)

- **Fetch-Decode-Execute Cycle**
    - `CPU.step()` -> fetch via `MMU.read(pid, vaddr)` -> decode via `CPU.decode(instr)` -> execute via `CPU._execute(op, args)` -> `CPU._update_flags(result)` sets `Z`/`N`; `JZ` reads `Z` to decide the branch.
    - Control instructions update PC inside `CPU._execute(...)` (e.g. `JMP`, `JZ`).
    - System call: `SYSCALL` triggers `CPU.raise_interrupt('SYSCALL', a, b)` -> `CPU._syscall_handler(a, b)`.
    - Faults: Invalid opcode or divide-by-zero raise `CPU.raise_interrupt('TRAP', reason, pid)`, which invokes `CPU._trap_handler(...)`.

---

### Module 2 - Memory System: Paging, L1/L2, and Memory Allocator

- **Data Path (Read)**
    CPU.step()
      -> MMU.read(pid, vaddr)
        -> MMU.translate(pid, vaddr) 
        -> L1.get(paddr) or L2.get(paddr) or RAM.read(paddr)
        -> (on miss) L2.put(paddr, value); L1.put(paddr, value)
        -> return value

- **Data Path (Write)**
    CPU._execute(STORE, ...)
    -> MMU.write(pid, vaddr, value)
        -> MMU.translate(pid, vaddr)
        -> RAM.write(paddr, value)   
        -> L1.put(paddr, value); L2.put(paddr, value) 

- **Write Policy**
    - The simulator uses a **write-through** model (writes go to RAM and are mirrored into L1/L2).

- **Paging and Mapping**
    - `MemoryTable.allocate(pid, words)` reserves a physical range of memory.
    - `MMU.map_pages(pid, words)` creates per-process page table entries (`PageTableEntry`).
    - The loader writes code / data into RAM via `MMU.write(pid, vaddr, value)`.

- **Caches**
    - Both caches are FIFO:
        - `FIFOCache.get(addr)` -> returns value or `None`
        - `FIFOCache.put(addr, value)` -> may evict the oldest entry

- **Allocator / Memory Table**
    - `MemoryTable.allocate(pid, words)`
    - `MemoryTable.deallocate(pid)`
    - `MemoryTable.print_status()` -> Shows freed and filled ranges of memory

---

### Module 3 - Scheduling (Round Robin)

This simulator implements **Round-Robin** scheduling.

- **Ready / Blocked Queues**
    -  `Scheduler.add_ready(pid)` -> Enqueue PID at tail of FIFO ready queue.
    - `Scheduler.pop_next()` -> Dequeue PID from head.
    - `Scheduler.add_blocked(pid)` / `Scheduler.unblock(pid)` -> Move PIDs between blocked and ready.

- **Dispatch and Context Switches**
    - `CPU.dispatch(next_pid)`
        - If a process was running, move it back to READY (unless it is blocked / terminated).
        - Set `CPU.current = next_pid`
        - Mark its PCB state to `RUNNING` and print `[DISPATCH] PID = ... | PC = ...`

- **Timer Driven Rotation of Process (RR)**
    - The timer interrupt calls `CPU._timer_handler(...)` which:
        - Moves the current process back to READY (if still runnable)
        - Calls `Scheduler.pop_next()` and `CPU.dispatch(next_pid)`.

---

### Module 4 - Interrupts and Dispatcher

- **IVT (Interrupt Vector Table)**
    - `CPU.IVT = { 'TIMER': CPU._timer_handler, 'IO': CPU._io_handler, 'SYSCALL': CPU._syscall_handler, 'TRAP': CPU._trap_handler }`

- **Raising / Handling Interrupts**
    - Any subsystem (including the CPU itself) can call:
        - `CPU.raise_interrupt('TIMER')`
        - `CPU.raise_interrupt('IO', pid)`
        - `CPU.raise_interrupt('SYSCALL', code, arg)`
        - `CPU.raise_interrupt('TRAP', reason, pid)`
    - CPU swaps to kernel mode, calls the handler from the IVT, updates PCB states / queues, then invokes the dispatcher when needed.
    - `_timer_handler` performs **preemption**: it re-queues the current PID (if runnable) and then calls `Scheduler.pop_next()` -> `CPU.dispatch(...)`.

- **I/O Path**
    - When an instruction simulates I/O, the process is blocked:
        - `Scheduler.add_blocked(pid)`
        - Later, an event completes I/O:
            `CPU._io_handler(pid)` -> `Scheduler.unblock(pid)` -> then possibly `CPU.dispatch(next_pid)` 

---

### Module 5 - Multiprogramming / Process Lifecycle

- **PCB Structure**
    - `PCB(pid, pc, registers, flags, page_table, state, ...)`
        - `PCB.pc`, `PCB.registers`, `PCB.flags`
        - `PCB.page_table` (used by `MMU.translate(pid, vaddr)`)
        - Five State Process Model
            - `PCB.state` = `{NEW, READY, RUNNING, BLOCKED, TERMINATED}`

- **Process Creation and Loading**
    - `Kernel.create_process(program, priority=...)`
        - `MemoryTable.allocate(pid, words)`
        - `MMU.map_pages(pid, words)`
        - Load words via `MMU.write(pid, vaddr, value)`
        - `Scheduler.add_ready(pid)`

- **Main Loop**
    - `Kernel.run(max_steps=...)`
        - `Scheduler.pop_next()` -> `CPU.dispatch(pid)`
        - Repeatedly call `CPU.step()` (and handle interrupts) until all processes terminate or step maximum is reached.
        - On termination, `MemoryTable.deallocate(pid)` frees the process’s physical range and returns pages to the free list.

---

### Notes
- Caches are functional FIFO.
- SYSCALLs are minimal by design (clear entry and exit to kernel)
- Concurrency is preemptive via RR; address spaces are isolated per process via page tables.

---

## Example Processes Used
The simulation runs **five sample processes**, each showing a different type of workload:

| PID | Program Type | Description |
|-----|---------------|--------------|
| 1 | CPU-bound | Mostly arithmetic, no I/O. |
| 2 | I/O-bound | Alternates between I/O and arithmetic. |
| 3 | Mixed | Includes arithmetic, logic, and I/O operations. |
| 4 | Logic test | Uses AND/OR/STORE to test logical operations. |
| 5 | Division and jumps | Tests division, jumps, and flag behavior. |

---

## Output Logs

During a normal run you should see logs in this order and style:

- **Memory table initialization & per-PID allocation/load**
  - Initialization and full free range:
    - `[MEMORY TABLE] Initialized memory table`
    - `Free: 0 - 2047`
  - Per-PID allocations and program loads (ranges and page counts):
    - `[MEM] Allocate PID 1 -> 0 - 75`
    - `[LOAD] PID = 1 | Words = 12 | Pages = 2`
    - … repeated for PIDs 2–5 with their ranges and pages.

- **Dispatcher Activity (Round-Robin)**
  - Context switches clearly labeled:
    - `[DISPATCH] PID = 1 | PC = 0`
    - `[DISPATCH] PID = 3 | PC = 0`
    - `[DISPATCH] PID = 5 | PC = 0`
    - … etc.

- **Instruction Fetch Trace**
  - Each fetched instruction includes PID, PC, and decoded IR tuple:
    - `[FETCH] PID = \`1\` | PC = 0 | IR = (4, 100)`
    - `[FETCH] PID = \`4\` | PC = 2 | IR = (7, 102)`
    - … etc.

- **Interrupts**
  - **Timer Preemption** driving RR rotation:
    - `[INT] TIMER -> OS dispatcher`
  - **Syscalls**:
    - `[INT] SYSCALL from pid = 4 | code = 4`
  - **Traps / Faults** (with reason):
    - `[INT] TRAP from pid = 5 | reason = unsupported operand type(s) for //: 'NoneType' and 'int'`

- **Process Teardown & Memory Reclamation**
  - Per-PID frees followed by updated memory table snapshots:
    - `[MEM] Free PID = 1`
    - `[MEMORY TABLE]` … (shows “Used by PID …” / “Free …” ranges)
    - … repeated as PIDs 2–5 are freed until the table returns to `Free: 0 - 2047`.

- **Shutdown Summary & Stats**
  - Terminal banner, cache statistics, and final per-PID state lines:
    - `[SHUTDOWN] Simulation complete.`
    - `L1 Cache Hits: 20, Misses: 27`
    - `L2 Cache Hits: 6, Misses: 21`
    - `PID 1 | State: READY | ACC = 10 | PC = 10`
    - `PID 2 | State: BLOCKED | ACC = 1 | PC = 2`
    - `PID 3 | State: BLOCKED | ACC = 6 | PC = 4`
    - `PID 4 | State: TERMINATED | ACC = 3 | PC = 5`
    - `PID 5 | State: TERMINATED | ACC = -1 | PC = 8`
    - `Total Allocations: 0`


# How to Run - From Working Directory
```bash
python3 Project2.py
```

---
