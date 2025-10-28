# Project 2 - Operating System Simulation (Multiple Process Scheduling)
**Course:** CSAS 3111
**Group:** Kyle Collins, Joseph Lodge, Antonio Marin, and Emma Trusio
**Professor:** Professor Ashlin Johnsy
**Date:** October 27, 2025

---

# Overview
This project builds off **Project 1** by taking our basic CPU and memory systems and turning them into a working simulation of an **operating system** scheduling and handling multiple process at a time.

It includes everything a real OS would need at a basic level:
- CPU: Fetches and executes instructions
- MMU: Handles caching and paging
- Process Scheduling: Allows multiple programs to share the CPU
- Interrupts & I/O Handling: Allows the system to multitask

---

# System Breakdown

### 1. CPU and Instruction Cycle
- The CPU runs through a **fetch-decode-execute** cycle using the `step()` function.
- It keeps track of:
    - **PC (Program Counter)** - points to the next instruction's address to be executed
    - **ACC (Accumulator)** - stores arithmetic results
    - **IR (Instruction Register)** - the current instruction being executed
    - **Flags** - 'ZF', 'CF', and 'VF' to track zero, carry and overflow conditions
- The instruction set includes:
    ADD, SUB, MUL, DIV, LOAD, STORE, AND, OR, JUMP, JZ, SYSCALL, IO
- The CPU updates flags automatically after arithmetic or logical operations.  
- If something invalid happens (like divide-by-zero or an undefined opcode), it triggers a **TRAP interrupt**, just like real hardware would.

---

### 2. Memory System
- **RAM** acts as the main memory of the system, using a list of store words.
- Two cache levels (**L1** and **L2**) are implemented with the `FIFOCache` class. These work on a **First-In-First-Out** replacement policy, keeping recently accessed data ready for faster access.
- The **MMU (Memory Management Unit)** handles **virtual memory** translation. Each process gets its own **page table**, which maps virtual addresses to physical frames in RAM.
- The **MemoryTable** and **MemoryBlock** classes handle memory allocation and freeing. If a process ends, its blocks are deallocated, and any free space is merged together again (OS memory compaction).
    - At process creation **[MEM] Allocation** logs show the address range assigned.
    - During runtime, **[MEMORY TABLE]** snapshots display all used and free regions in memory.
    - When a process terminates, **[MEM] Free** logs indicate released memory, followed by an automatic merging of adjacent free blocks taken by other processes.
This structure shows how different layers of memory (cache, RAM, virtual memory) all work together to store and retrieve data efficiently.

---

### 3. Process Scheduling
- Each process is represented by a **PCB (Process Control Block)** that holds its registers, flags, and state.
- The **Scheduler** manages two queues:
    - **Ready queue** for processes waiting to run
    - **Blocked queue** for processes that are paused (usually waiting on I/O)
- The CPU uses **round-robin scheduling** - each processruns for a short time slice (5 instructions) before the **TIMER interrupt** forces a switch.
- This simulates how an operating systems shares CPU time fairly between programs.
The simulation also adds **priority scheduling**, so higher priority processes can take precedence over lower ones.

---

### 4. Interrupt Handling
- The CPU uses an **Interrupt Vector Table (IVT)** to handle different types of interrupts:
    - `TIMER` – time slice expired  
    - `IO` – input/output operation completed  
    - `SYSCALL` – process finished or requested OS service  
    - `TRAP` – error or invalid operation  
- Each interrupt calls a specific handler that decides what to do (switch process, terminate, or continue).
- For example, when the timer goes off, the CPU saves the current process, marks it as READY, and picks the next one from the queue.

---

### 5. I/O and Multithreading
- I/O is simulated using the **threading, time, and random** libraries in Python.
- When a process executes an `IO` instruction, it’s marked as **BLOCKED**, and a separate thread starts a **random sleep** (between 0.05 and 0.1 seconds).  
- When that sleep finishes, the system raises an `IO` interrupt to mark the process as ready again.  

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
- Expected output logs show:
    - Which process was running  
    - Which instruction was fetched  
    - Which interrupts occurred  
    - Cache performance (hits and misses)  
    - Final register and state values  

---

# How to Run - From Working Directory
```bash
python3 Project2.py
```

---