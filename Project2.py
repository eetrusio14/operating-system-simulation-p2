import threading
import time
import random

RAM_SIZE = 2048  # total words in main memory
PAGE_SIZE = 64   # words per page/frame
NUM_PAGES = RAM_SIZE // PAGE_SIZE  # total frames available
L1_SIZE = 64     # entries for L1 cache
L2_SIZE = 128    # entries for L2 cache
TIME_SLICE_INSTR = 5  # number of instructions per time slice for round robin
IO_MIN = 0.05    # minimum simulated I/O delay in seconds
IO_MAX = 0.10    # maximum simulated I/O delay in seconds

# Opcodes for instructions
ADD = 0 # addition
SUB = 1 # subtraction
MUL = 2 # multiplication
DIV = 3 # integer division
LOAD = 4 # load from memory to accumulator
STORE = 5 # store accumulator to memory
AND = 6 # bitwise AND
OR = 7 # bitwise OR
JUMP = 8 # unconditional jump
JZ = 9 # jump if zero
SYSCALL = 10 # system call
IO = 11 # simulated I/O operation
NOP = -1 # no operation, consumes time and performs nothing

# Purpose: Represents a FIFO cache with capacity, replacement, and hit/miss tracking
class FIFOCache:
    def __init__(self, capacity, name):
        self.capacity = capacity
        self.name = name
        self.store = {}  # address:value entries
        self.order = []  # maintains FIFO eviction order
        self.hits = 0    # total cache hits
        self.misses = 0  # total cache misses

    # Retrieves a value from cache and updates hit/miss counters
    def get(self, addr):
        if addr in self.store:
            self.hits += 1
            return self.store[addr]
        self.misses += 1
        return None

    # Adds or replaces a cache entry using FIFO eviction
    def put(self, addr, value):
        if addr not in self.store:
            if len(self.store) >= self.capacity:
                old = self.order.pop(0)
                if old in self.store:
                    del self.store[old]
            self.order.append(addr)
        self.store[addr] = value


# Purpose: Represents system main memory (RAM) with read/write operations
class RAM:
    def __init__(self, size):
        self.size = size
        self.mem = [0] * size  # list simulating RAM cells
        self.lock = threading.Lock()  # ensures thread safety

    # Reads one word from RAM
    def read(self, addr):
        if addr < 0 or addr >= self.size:
            raise Exception('RAM read out of bounds')
        return self.mem[addr]

    # Writes one word to RAM
    def write(self, addr, val):
        if addr < 0 or addr >= self.size:
            raise Exception('RAM write out of bounds')
        self.mem[addr] = val


# Purpose: Represents a memory block allocated to a process for tracking
class MemoryBlock:
    def __init__(self, pid, start, end, isFree):
        self.processID = pid
        self.start = start
        self.end = end
        self.isFree = isFree


# Purpose: Represents the system’s memory allocation table
class MemoryTable:
    def __init__(self):
        self.blocks = [MemoryBlock(-1, 0, RAM_SIZE - 1, 1)]
        self.lock = threading.Lock()
        print("[MEMORY TABLE] Initialized memory table")
        self.print_status()

    # Allocates a contiguous block of memory for a process
    def allocate(self, pid, size_words):
        with self.lock:
            for blk in self.blocks:
                if blk.isFree == 1 and (blk.end - blk.start + 1) >= size_words:
                    alloc_start = blk.start
                    alloc_end = alloc_start + size_words - 1
                    blk.start = alloc_end + 1
                    self.blocks.insert(0, MemoryBlock(pid, alloc_start, alloc_end, 0))
                    if blk.start > blk.end:
                        blk.isFree = 0
                        blk.processID = pid
                    print(f"[MEM] Allocate PID {pid} -> {alloc_start} - {alloc_end}")
                    self.print_status()
                    return alloc_start, alloc_end
        raise Exception('Out of RAM!')

    # Frees all blocks owned by a process and coalesces adjacent free blocks
    def deallocate(self, pid):
        with self.lock:
            for blk in self.blocks:
                if blk.processID == pid:
                    blk.isFree = 1
                    blk.processID = -1
                    freed_any = True
            if freed_any:
                print(f"[MEM] Free PID = {pid}")
                self.print_status()
            # combine adjacent free blocks
            self.blocks.sort(key=lambda b: b.start)
            i = 0
            while i < len(self.blocks) - 1:
                cur = self.blocks[i]
                nxt = self.blocks[i + 1]
                if cur.isFree == 1 and nxt.isFree == 1 and cur.end + 1 == nxt.start:
                    cur.end = nxt.end
                    self.blocks.pop(i + 1)
                else:
                    i += 1
            if freed_any:
                self.print_status()

    # Prints the current memory allocation status of each created process
    def print_status(self):
        print("\n[MEMORY TABLE]")
        for blk in self.blocks:
            label = "Free" if blk.isFree == 1 else (f"Used by PID {blk.processID}")
            print(f"{label}: {blk.start} - {blk.end}")


# Purpose: Represents a page table entry mapping a virtual page to a physical frame
class PageTableEntry:
    def __init__(self, vpn, ppn, valid):
        self.vpn = vpn  # virtual page number
        self.ppn = ppn  # physical page number
        self.valid = valid  # valid bit for mapping status


# Purpose: Represents the Memory Management Unit (MMU) performing address translation
class MMU:
    def __init__(self, ram, l1, l2):
        self.ram = ram
        self.l1 = l1
        self.l2 = l2
        self.free_frames = []
        i = 0
        while i < NUM_PAGES:
            self.free_frames.append(i)
            i += 1
        self.ptables = {}  # page tables per process
        self.pt_lock = threading.Lock()

    # Creates new page table entries for a process
    def map_pages(self, pid, num_pages):
        with self.pt_lock:
            if pid not in self.ptables:
                self.ptables[pid] = {}
            pt = self.ptables[pid]
            for _ in range(num_pages):
                if len(self.free_frames) == 0:
                    raise Exception('Out of physical frames')
                ppn = self.free_frames.pop(0)
                vpn = len(pt)
                pt[vpn] = PageTableEntry(vpn, ppn, True)

    # Translates a virtual address into a physical address
    def translate(self, pid, vaddr):
        vpn = vaddr // PAGE_SIZE
        offset = vaddr % PAGE_SIZE
        pt = self.ptables.get(pid, {})
        pte = pt.get(vpn)
        if pte is None or not pte.valid:
            raise Exception(f"Page fault for PID {pid} at VPN {vpn}")
        ppn = pte.ppn
        paddr = ppn * PAGE_SIZE + offset
        return paddr

    # Reads a value from memory using cache and address translation
    def read(self, pid, vaddr):
        paddr = self.translate(pid, vaddr)
        val = self.l1.get(paddr)
        if val is not None:
            return val
        val = self.l2.get(paddr)
        if val is None:
            val = self.ram.read(paddr)
            self.l2.put(paddr, val)
        self.l1.put(paddr, val)
        return val

    # Writes a value to memory and updates caches
    def write(self, pid, vaddr, value):
        paddr = self.translate(pid, vaddr)
        self.ram.write(paddr, value)
        self.l1.put(paddr, value)
        self.l2.put(paddr, value)


# Purpose: Represents a Process Control Block (PCB) for process tracking
class PCB:
    def __init__(self, pid):
        self.pid = pid
        self.pc = 0  # program counter
        self.acc = 0  # accumulator
        self.ir = (NOP, None)  # instruction register (opcode, operand)
        self.zf = 0  # zero flag
        self.cf = 0  # carry/borrow flag (or general overflow to range)
        self.vf = 0  # overflow flag (signed overflow)
        self.state = 'NEW'
        self.priority = 0  # higher value = higher priority
        self.program_len = 0
        self.page_table_pages = 0
        self.mem_start = -1 # reserved for future use
        self.mem_end = -1 # reserved for future use


# Purpose: Represents the OS scheduler with ready and blocked queues
class Scheduler:
    def __init__(self):
        self.ready = []  # ready queue for processes
        self.blocked = []  # blocked queue for I/O or waiting processes
        self.lock = threading.Lock()

    # Adds a process to the ready queue
    def add_ready(self, pid):
        with self.lock:
            if pid not in self.ready:
                self.ready.append(pid)

    # Adds a process to the blocked queue
    def add_blocked(self, pid):
        with self.lock:
            if pid not in self.blocked:
                self.blocked.append(pid)

    # Retrieves the next process from the ready queue
    def pop_next(self):
        with self.lock:
            if len(self.ready) > 0:
                return self.ready.pop(0)
            return None

    # Moves a process from blocked to ready
    def unblock(self, pid):
        with self.lock:
            if pid in self.blocked:
                self.blocked.remove(pid)
            self.ready.append(pid)


# Purpose: Represents the CPU responsible for executing instructions and handling interrupts
class CPU:
    def __init__(self, mmu, ram, scheduler, pcb_table):
        self.mmu = mmu
        self.ram = ram
        self.sched = scheduler
        self.pcbs = pcb_table
        self.current = None  # current running process
        self.kernel_mode = False  # interrupt handling flag
        self.global_tick = 0  # instruction counter for round robin
        self.IVT = {  # interrupt vector table
            'TIMER': self._timer_handler,
            'IO': self._io_handler,
            'SYSCALL': self._syscall_handler,
            'TRAP': self._trap_handler
        }

    # Switches CPU control to the next process
    def dispatch(self, next_pid):
        if self.current is not None:
            oldpcb = self.pcbs[self.current]
            if oldpcb.state == 'RUNNING':
                oldpcb.state = 'READY'
                self.sched.add_ready(oldpcb.pid)
        self.current = next_pid
        if next_pid is not None:
            pcb = self.pcbs[next_pid]
            pcb.state = 'RUNNING'
            print(f"[DISPATCH] PID = {pcb.pid} | PC = {pcb.pc}")

    # Raises an interrupt and calls its corresponding handler
    def raise_interrupt(self, name, a=None, b=None):
        handler = self.IVT.get(name)
        if handler is not None:
            self.kernel_mode = True
            handler(a, b)
            self.kernel_mode = False

    # Decodes an instruction register into opcode and operand
    def decode(self, ir):
        opcode, operand = ir
        return opcode, operand

    # Executes one CPU instruction cycle
    def step(self):
        if self.current is None:
            self.dispatch(self.sched.pop_next())
            if self.current is None:
                return False
        pcb = self.pcbs[self.current]
        if pcb.state != 'RUNNING':
            return False
        try:
            word = self.mmu.read(pcb.pid, pcb.pc)
        except Exception as e:
            self.raise_interrupt('TRAP', pcb.pid, str(e))
            return False
        pcb.ir = word if isinstance(word, tuple) else (word, None)
        print(f"[FETCH] PID = `{pcb.pid}` | PC = {pcb.pc} | IR = {pcb.ir}")
        pcb.pc += 1
        opcode, operand = self.decode(pcb.ir)
        did = self._execute(pcb, opcode, operand)
        self.global_tick += 1
        if did and (self.global_tick % TIME_SLICE_INSTR == 0):
            self.raise_interrupt('TIMER')
        return did

    # Updates ZF/CF/VF based on operation and result (32-bit signed model)
    def _update_flags(self, pcb, before, opnd, result, op_name):
        pcb.zf = 1 if result == 0 else 0
        # 32-bit signed range
        MIN32 = -2147483648
        MAX32 = 2147483647
        pcb.cf = 1 if (result < MIN32 or result > MAX32) else 0
        pcb.vf = 0
        if op_name in ('ADD', 'SUB'):
            a = before
            b = opnd if op_name == 'ADD' else -opnd
            # signed overflow: when a and b have same sign but result differs
            if (a >= 0 and b >= 0 and result < 0) or (a < 0 and b < 0 and result >= 0):
                pcb.vf = 1
        elif op_name == 'MUL':
            # simple overflow detection for multiplication
            if result < MIN32 or result > MAX32:
                pcb.vf = 1
        elif op_name == 'DIV':
            # division overflow rare; set 0 by default
            pcb.vf = 0

    # Executes the instruction currently loaded in IR
    def _execute(self, pcb, opcode, operand):
        try:
            if opcode == NOP:
                return True

            if opcode == LOAD:
                val = self.mmu.read(pcb.pid, operand)
                if isinstance(val, tuple):
                    raise Exception('LOAD attempted to read instruction word as data')
                before = pcb.acc
                pcb.acc = int(val)
                self._update_flags(pcb, before, val, pcb.acc, 'LOAD')

            elif opcode == STORE:
                self.mmu.write(pcb.pid, operand, int(pcb.acc))
                # flags unchanged for store; keep last arithmetic flags

            elif opcode == ADD:
                val = self.mmu.read(pcb.pid, operand)
                before = pcb.acc
                pcb.acc = int(pcb.acc) + int(val)
                self._update_flags(pcb, before, val, pcb.acc, 'ADD')

            elif opcode == SUB:
                val = self.mmu.read(pcb.pid, operand)
                before = pcb.acc
                pcb.acc = int(pcb.acc) - int(val)
                self._update_flags(pcb, before, val, pcb.acc, 'SUB')

            elif opcode == MUL:
                val = self.mmu.read(pcb.pid, operand)
                before = pcb.acc
                pcb.acc = int(pcb.acc) * int(val)
                self._update_flags(pcb, before, val, pcb.acc, 'MUL')

            elif opcode == DIV:
                val = self.mmu.read(pcb.pid, operand)
                if int(val) == 0:
                    raise Exception('Divide by zero')
                before = pcb.acc
                pcb.acc = int(pcb.acc / int(val))  # integer division toward zero
                self._update_flags(pcb, before, val, pcb.acc, 'DIV')

            elif opcode == AND:
                val = self.mmu.read(pcb.pid, operand)
                before = pcb.acc
                pcb.acc = int(pcb.acc) & int(val)
                self._update_flags(pcb, before, val, pcb.acc, 'AND')

            elif opcode == OR:
                val = self.mmu.read(pcb.pid, operand)
                before = pcb.acc
                pcb.acc = int(pcb.acc) | int(val)
                self._update_flags(pcb, before, val, pcb.acc, 'OR')

            elif opcode == JUMP:
                pcb.pc = int(operand)

            elif opcode == JZ:
                if pcb.zf == 1:
                    pcb.pc = int(operand)

            elif opcode == IO:
                pcb.state = 'BLOCKED'
                self.sched.add_blocked(pcb.pid)
                t = threading.Thread(target=self._finish_io_after_delay, args=(pcb.pid,))
                t.daemon = True
                t.start()
                self.dispatch(self.sched.pop_next())

            elif opcode == SYSCALL:
                self.raise_interrupt('SYSCALL', pcb.pid, operand)

            else:
                raise Exception(f'Invalid opcode {opcode}')

            return True

        except Exception as e:
            self.raise_interrupt('TRAP', pcb.pid, str(e))
            return False

    # Completes I/O after a randomized delay
    def _finish_io_after_delay(self, pid):
        time.sleep(random.uniform(IO_MIN, IO_MAX))
        self.raise_interrupt('IO', pid)

    # Handles timer interrupt for process switching (with priority consideration)
    def _timer_handler(self, a=None, b=None):
        print("[INT] TIMER -> OS dispatcher")
        # sort ready by priority (high to low) before dispatch for simple preemption
        self.sched.ready.sort(key=lambda pid: self.pcbs[pid].priority, reverse=True)
        self.dispatch(self.sched.pop_next())

    # Handles I/O completion interrupt (with priority consideration)
    def _io_handler(self, pid, b=None):
        print(f"[INT] IO completion for pid = {pid}")
        self.sched.unblock(pid)
        # sort ready by priority so higher priority gets picked next
        self.sched.ready.sort(key=lambda pid: self.pcbs[pid].priority, reverse=True)
        if self.current is None:
            self.dispatch(self.sched.pop_next())

    # Handles system call interrupt
    def _syscall_handler(self, pid, code):
        print(f"[INT] SYSCALL from pid = {pid} | code = {code}")
        self.pcbs[pid].state = 'TERMINATED'

    # Handles trap or fatal error interrupt
    def _trap_handler(self, pid, reason):
        print(f"[INT] TRAP from pid = {pid} | reason = {reason}")
        pcb = self.pcbs[pid]
        pcb.state = 'TERMINATED'
        if self.current == pid:
            self.current = None


# Purpose: Represents the OS Kernel that loads programs and runs the simulation
class Kernel:
    def __init__(self):
        self.ram = RAM(RAM_SIZE)
        self.l1 = FIFOCache(L1_SIZE, "L1")
        self.l2 = FIFOCache(L2_SIZE, "L2")
        self.mmu = MMU(self.ram, self.l1, self.l2)
        self.mem_table = MemoryTable()
        self.scheduler = Scheduler()
        self.pcbs = {}  # PCB storage
        self.cpu = CPU(self.mmu, self.ram, self.scheduler, self.pcbs)
        self.running = True

    # Loads a program into memory and initializes its PCB
    def create_process(self, pid, program):
        prog_words = len(program)
        data_words = 64
        total_words = prog_words + data_words
        alloc_start, alloc_end = self.mem_table.allocate(pid, total_words)
        num_pages = (total_words + PAGE_SIZE - 1) // PAGE_SIZE
        self.mmu.map_pages(pid, num_pages)
        pcb = PCB(pid)
        pcb.state = 'READY'
        pcb.program_len = prog_words
        pcb.page_table_pages = num_pages
        self.pcbs[pid] = pcb
        self.scheduler.add_ready(pid)
        for i in range(prog_words):
            self.mmu.write(pid, i, program[i])
        for i in range(prog_words, total_words):
            self.mmu.write(pid, i, 0)
        print(f"[LOAD] PID = {pid} | Words = {prog_words} | Pages = {num_pages}")

    # Runs the main simulation loop until all processes terminate
    def run(self, max_steps):
        steps = 0
        # Continue executing until every process is TERMINATED
        while any(p.state not in ('TERMINATED',) for p in self.pcbs.values()) and steps < max_steps:
            executed = self.cpu.step()
            steps += 1
            # If CPU idle but there are blocked processes, wait briefly
            if (not executed) and self.scheduler.blocked and not self.scheduler.ready:
                time.sleep(0.01)
        self.shutdown()

    # Prints a summary of results, frees memory, and shows cache statistics
    def shutdown(self):
        self.running = False
        # free memory for all processes (simulated deallocation)
        for pid in list(self.pcbs.keys()):
            self.mem_table.deallocate(pid)
        self.mem_table.print_status()
        print("\n[SHUTDOWN] Simulation complete.")
        print(f"L1 Cache Hits: {self.l1.hits}, Misses: {self.l1.misses}")
        print(f"L2 Cache Hits: {self.l2.hits}, Misses: {self.l2.misses}")
        for pid, p in sorted(self.pcbs.items()):
            print(f"PID {pid} | State: {p.state} | ACC = {p.acc} | PC = {p.pc}")
        print(f"Total Allocations: {len([b for b in self.mem_table.blocks if not b.isFree])}")


# Generates a CPU-bound process that performs arithmetic
def prog_cpu_bound():
    DATA = 100
    P = [(LOAD, DATA)]
    for i in range(10):  # i = iteration index
        P.append((ADD, DATA))
    P.append((SYSCALL, 1))
    return P

# Generates an I/O-bound process alternating I/O and arithmetic
def prog_io_bound():
    DATA = 100
    P = [(LOAD, DATA)]
    for i in range(5):  # i = iteration index
        P.append((IO, None))
        P.append((ADD, DATA))
    P.append((SYSCALL, 2))
    return P

# Generates a mixed workload combining arithmetic and I/O
def prog_mixed():
    A, B = 100, 101
    P = [
        (LOAD, A),
        (ADD, B),
        (MUL, B),
        (IO, None),
        (SUB, A),
        (JZ, 10),
        (SYSCALL, 3)
    ]
    return P

# Generates a process testing logical operations (AND, OR)
def prog_logic_test():
    X, Y, Z = 100, 101, 102
    P = [
        (LOAD, X),      # acc = mem[100]
        (AND, Y),       # acc = acc & mem[101]
        (OR, Z),        # acc = acc | mem[102]
        (STORE, 103),   # store result to mem[103]
        (SYSCALL, 4)
    ]
    return P

# Generates a process testing division, jumps, and flags
def prog_div_jump():
    A, B = 104, 105
    P = [
        (LOAD, A),      # acc = mem[104]
        (DIV, B),       # acc = acc / mem[105]
        (SUB, B),       # acc = acc - mem[105]
        (JZ, 6),        # jump if zero (should skip SYSCALL if acc != 0)
        (JUMP, 7),      # unconditional jump to end
        (ADD, A),       # skipped unless acc == 0
        (SYSCALL, 5)
    ]
    return P

# Initializes the kernel and starts the simulation
if __name__ == "__main__":
    k = Kernel()
    A = prog_cpu_bound()
    B = prog_io_bound()
    C = prog_mixed()
    D = prog_logic_test()
    E = prog_div_jump()
    k.create_process(1, A)
    k.create_process(2, B)
    k.create_process(3, C)
    k.create_process(4, D)
    k.create_process(5, E)
    for pid in (1, 2, 3, 4, 5):
        k.mmu.write(pid, 100, 1)
        k.mmu.write(pid, 101, 2)
        k.mmu.write(pid, 102, 3)
        k.mmu.write(pid, 103, 0)
        k.mmu.write(pid, 104, 12)
        k.mmu.write(pid, 105, 4)
    k.pcbs[3].priority = 2
    k.pcbs[2].priority = 1
    k.pcbs[1].priority = 0
    k.pcbs[4].priority = 1
    k.pcbs[5].priority = 2
    k.run(max_steps=1500)