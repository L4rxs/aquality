import { Navbar } from './components/layout/Navbar';
import { Footer } from './components/layout/Footer';
import { HeroSection } from './components/sections/HeroSection';
import { EpanetSection } from './components/sections/EpanetSection';
import { SimulationSection } from './components/sections/SimulationSection';
import { FeatureSplitSection } from './components/sections/FeatureSplitSection';
import { FeatureGridSection } from './components/sections/FeatureGridSection';
import { BalanceSection } from './components/sections/BalanceSection';
import { SolutionsSection } from './components/sections/SolutionsSection';
import { CTASection } from './components/sections/CTASection';

function App() {
  return (
    <div className="min-h-screen flex flex-col font-sans">
      <Navbar />
      
      <main className="flex-1">
        <HeroSection />
        <FeatureSplitSection />
        <FeatureGridSection />
        <EpanetSection />
        <SimulationSection />
        <BalanceSection />
        <SolutionsSection />
        <CTASection />
      </main>

      <Footer />
    </div>
  );
}

export default App;
