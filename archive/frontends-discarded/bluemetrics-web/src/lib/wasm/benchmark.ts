import { EpanetWrapper } from './epanet-wrapper';

export async function runBenchmark(modelInp: string, iterations = 50) {
  const wrapper = new EpanetWrapper();
  await wrapper.initialize(modelInp);
  
  const results = [];
  const memories = [];
  
  for (let i = 0; i < iterations; i++) {
    const startMemory = (performance as any).memory?.usedJSHeapSize || 0;
    const start = performance.now();
    
    await wrapper.simulate([]);
    
    const duration = performance.now() - start;
    const endMemory = (performance as any).memory?.usedJSHeapSize || 0;
    const memoryUsedMb = (endMemory - startMemory) / 1024 / 1024;
    
    memories.push(memoryUsedMb);
    
    results.push({
      iteration: i + 1,
      duration_ms: duration,
      memory_used_mb: memoryUsedMb > 0 ? memoryUsedMb : 0,
    });
  }
  
  const memoryPerIteration = memories.reduce((a, b) => a + (b > 0 ? b : 0), 0) / memories.length;
  
  console.log(`Memory per iteration: ${memoryPerIteration.toFixed(2)}MB`);
  
  if (memoryPerIteration > 1.0) {
    throw new Error(`Memory leak detected: ${memoryPerIteration.toFixed(2)}MB/iter`);
  }
  
  wrapper.dispose();
  return results;
}
