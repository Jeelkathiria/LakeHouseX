import { ArchitectureSection } from "@/components/landing/ArchitectureSection";
import { CapabilitiesSection } from "@/components/landing/CapabilitiesSection";
import { CtaSection } from "@/components/landing/CtaSection";
import { HeroSection } from "@/components/landing/HeroSection";
import { ProductPreview } from "@/components/landing/ProductPreview";
import { TechStackSection } from "@/components/landing/TechStackSection";

export function HomePage() {
  return (
    <>
      <HeroSection />
      <ArchitectureSection />
      <CapabilitiesSection />
      <ProductPreview />
      <TechStackSection />
      <CtaSection />
    </>
  );
}
