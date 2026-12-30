//! Unbounded channel that is safe between threads of different priorities.
//!
//! The receiver of [`std::sync::mpsc`] spins while a sender is halfway through a send. If the
//! receiver has a higher priority than that sender and preempted it, the sender never gets to
//! finish and both hang. Here, waiting always blocks in FreeRTOS.

use std::{
    collections::VecDeque,
    sync::{Arc, Condvar, Mutex},
    time::Duration,
};

struct Shared<T> {
    queue: Mutex<VecDeque<T>>,
    available: Condvar,
}

pub struct Sender<T>(Arc<Shared<T>>);

pub struct Receiver<T>(Arc<Shared<T>>);

pub fn channel<T>() -> (Sender<T>, Receiver<T>) {
    let shared = Arc::new(Shared {
        queue: Mutex::new(VecDeque::new()),
        available: Condvar::new(),
    });
    (Sender(shared.clone()), Receiver(shared))
}

impl<T> Sender<T> {
    pub fn send(&self, value: T) {
        self.0.queue.lock().unwrap().push_back(value);
        self.0.available.notify_one();
    }
}

impl<T> Receiver<T> {
    pub fn try_recv(&self) -> Option<T> {
        self.0.queue.lock().unwrap().pop_front()
    }

    pub fn recv(&self) -> T {
        let mut queue = self.0.queue.lock().unwrap();
        loop {
            if let Some(value) = queue.pop_front() {
                return value;
            }
            queue = self.0.available.wait(queue).unwrap();
        }
    }

    pub fn recv_timeout(&self, timeout: Duration) -> Option<T> {
        let queue = self.0.queue.lock().unwrap();
        let (mut queue, _) = self
            .0
            .available
            .wait_timeout_while(queue, timeout, |queue| queue.is_empty())
            .unwrap();
        queue.pop_front()
    }
}
