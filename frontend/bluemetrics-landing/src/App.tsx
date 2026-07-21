import { NotificationBar } from './components/layout/NotificationBar';
import { Navbar } from './components/layout/Navbar';
import { Footer } from './components/layout/Footer';
import { HeroSection } from './components/sections/HeroSection';
import { SocialProofSection } from './components/sections/SocialProofSection';
import { EpanetSection } from './components/sections/EpanetSection';
import { SimulationSection } from './components/sections/SimulationSection';
import { FeatureSplitSection } from './components/sections/FeatureSplitSection';
import { FeatureGridSection } from './components/sections/FeatureGridSection';
import { AISection } from './components/sections/AISection';
import { BalanceSection } from './components/sections/BalanceSection';
import { SolutionsSection } from './components/sections/SolutionsSection';
import { CTASection } from './components/sections/CTASection';

function App() {
  return (
    <div className="min-h-screen flex flex-col font-sans">
      <NotificationBar />
      <Navbar />
      
      <main className="flex-1">
        <HeroSection />
        <FeatureSplitSection />
        <FeatureGridSection />
        <SocialProofSection />
        <EpanetSection />
        <SimulationSection />
        <AISection />
        <BalanceSection />
        <SolutionsSection />
        <CTASection />
      </main>

      <Footer />
    </div>
  );
}

export default App;
